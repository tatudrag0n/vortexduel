#!/usr/bin/env python3
"""Round 13: server-side result verification.
- Matchmaker issues matchId bound to participant pids; Ratings claims it
  (exists, unused, participants subset, >=40s old, <2h old) before applying Elo.
- Per-pid result interval >=40s in Ratings.
- Rematch tokens issued by Matchmaker against the previous matchId.
"""
import pathlib

root = pathlib.Path(__file__).parent

def patch(path, pairs):
    text = path.read_text()
    for old, new in pairs:
        assert text.count(old) == 1, f"{path.name}: count={text.count(old)} for {old[:70]!r}"
        text = text.replace(old, new)
    path.write_text(text)
    print(f"{path.name}: {len(pairs)} patches ok")

# ------------------------------------------------------------------ worker.js
patch(root / "worker.js", [
    # header comment
    ("""// - Ratings: persistent Elo ratings keyed by a client-generated player id.
//   Results are reported by the match host (casual rating; no server sim).""",
     """// - Ratings: persistent Elo ratings keyed by a client-generated player id.
//   Results are reported by the match host (casual rating; no server sim),
//   but only for a matchId the Matchmaker issued to those exact participants,
//   at least MIN_MATCH_MS after issue, claimed exactly once."""),

    # constants
    ("""const ROOM_CHARS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789";""",
     """const ROOM_CHARS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789";
const MIN_MATCH_MS = 40000; // a real first-to-3 match cannot finish faster
const ISSUED_TTL_MS = 2 * 60 * 60 * 1000;
const RESULT_MIN_INTERVAL_MS = 40000; // per-pid spacing between rated results"""),

    # Ratings /result: load records, interval check, claim, then apply
    ("""      const seenKey = "match:" + String(body.matchId).slice(0, 80);
      if (await this.state.storage.get(seenKey)) return json({ error: "duplicate" }, 409);
      await this.state.storage.put(seenKey, Date.now());

      const records = [];
      for (const p of players) {
        records.push({ pid: p.pid, score: p.score, ...(await this.getPlayer(p.pid, p.name)) });
      }""",
     """      const seenKey = "match:" + String(body.matchId).slice(0, 80);
      if (await this.state.storage.get(seenKey)) return json({ error: "duplicate" }, 409);

      const records = [];
      for (const p of players) {
        records.push({ pid: p.pid, score: p.score, ...(await this.getPlayer(p.pid, p.name)) });
      }
      const now = Date.now();
      if (records.some((r) => now - (r.lastResultAt || 0) < RESULT_MIN_INTERVAL_MS)) {
        return json({ error: "too frequent" }, 429);
      }
      // The match must be one the Matchmaker actually formed for these
      // participants, old enough to have been played, and not yet claimed.
      try {
        const stub = this.env.MATCHMAKER.get(this.env.MATCHMAKER.idFromName("global"));
        const res = await stub.fetch("http://matchmaker/claim", {
          method: "POST",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({ matchId: String(body.matchId), pids: players.map((p) => p.pid) }),
        });
        if (!res.ok) {
          const data = await res.json().catch(() => ({}));
          return json({ error: data.error || "unverified match" }, res.status);
        }
      } catch (e) {
        return json({ error: "verification unavailable" }, 503);
      }
      await this.state.storage.put(seenKey, now);"""),

    # Ratings: persist lastResultAt
    ("""        await this.state.storage.put("p:" + r.pid, {
          name: r.name, rating: r.rating, games: r.games, wins: r.wins,
        });""",
     """        await this.state.storage.put("p:" + r.pid, {
          name: r.name, rating: r.rating, games: r.games, wins: r.wins, lastResultAt: now,
        });"""),

    # Matchmaker fetch: internal /claim + public /rematch endpoints
    ("""  async fetch(request) {
    const url = new URL(request.url);
    if (request.headers.get("Upgrade") !== "websocket") {
      return new Response("expected websocket", { status: 426 });
    }""",
     """  async issueMatch(pids, room) {
    const matchId = crypto.randomUUID();
    await this.state.storage.put("issued:" + matchId, {
      pids, room, issuedAt: Date.now(), used: false,
    });
    return matchId;
  }

  async cleanupIssued() {
    const all = await this.state.storage.list({ prefix: "issued:" });
    const cutoff = Date.now() - ISSUED_TTL_MS;
    for (const [key, rec] of all) {
      if (!rec || rec.issuedAt < cutoff) await this.state.storage.delete(key);
    }
  }

  async fetch(request) {
    const url = new URL(request.url);

    // Internal (Ratings -> Matchmaker): claim an issued match exactly once.
    if (url.pathname === "/claim" && request.method === "POST") {
      let body = null;
      try { body = await request.json(); } catch (e) {}
      if (!body || !body.matchId || !Array.isArray(body.pids)) return json({ error: "bad body" }, 400);
      const key = "issued:" + String(body.matchId).slice(0, 80);
      const rec = await this.state.storage.get(key);
      if (!rec) return json({ error: "unknown match" }, 403);
      if (rec.used) return json({ error: "duplicate" }, 409);
      const age = Date.now() - rec.issuedAt;
      if (age > ISSUED_TTL_MS) return json({ error: "match expired" }, 410);
      if (age < MIN_MATCH_MS) return json({ error: "match too short" }, 425);
      if (!body.pids.every((pid) => rec.pids.includes(pid))) {
        return json({ error: "participants mismatch" }, 403);
      }
      rec.used = true;
      await this.state.storage.put(key, rec);
      return json({ ok: true, issuedAt: rec.issuedAt });
    }

    // Public: host asks for a fresh matchId for a ranked rematch, chained to
    // the previous server-issued match so participants stay bound.
    if (url.pathname === "/rematch" && request.method === "POST") {
      let body = null;
      try { body = await request.json(); } catch (e) {}
      if (!body || !body.prevMatchId || !validPid(body.pid)) return json({ error: "bad body" }, 400);
      const prev = await this.state.storage.get("issued:" + String(body.prevMatchId).slice(0, 80));
      if (!prev || !prev.pids.includes(body.pid)) return json({ error: "unknown match" }, 403);
      if (Date.now() - prev.issuedAt < MIN_MATCH_MS) return json({ error: "match too short" }, 425);
      const matchId = await this.issueMatch(prev.pids, prev.room);
      return json({ ok: true, matchId });
    }

    if (request.headers.get("Upgrade") !== "websocket") {
      return new Response("expected websocket", { status: 426 });
    }"""),

    # Matchmaker: checkMatches becomes async and issues matchId
    ("""    this.sendQueue();
    this.checkMatches();
    await this.state.storage.setAlarm(Date.now() + 2000);""",
     """    this.sendQueue();
    await this.checkMatches();
    await this.state.storage.setAlarm(Date.now() + 2000);"""),

    ("""  checkMatches() {""",
     """  async checkMatches() {"""),

    ("""      const room = roomCode();
      const players = group.map((e) => ({ pid: e.pid, name: e.name, rating: e.rating }));
      group.forEach((e, i) => {
        try {
          e.ws.send(JSON.stringify({
            type: "matched",
            room,
            role: i === 0 ? "host" : "guest",
            players,
          }));
        } catch (err) {}
        try { e.ws.close(1000, "matched"); } catch (err) {}
      });""",
     """      const room = roomCode();
      const players = group.map((e) => ({ pid: e.pid, name: e.name, rating: e.rating }));
      const matchId = await this.issueMatch(players.map((p) => p.pid), room);
      group.forEach((e, i) => {
        try {
          e.ws.send(JSON.stringify({
            type: "matched",
            room,
            role: i === 0 ? "host" : "guest",
            players,
            matchId,
          }));
        } catch (err) {}
        try { e.ws.close(1000, "matched"); } catch (err) {}
      });"""),

    ("""  async alarm() {
    this.checkMatches();""",
     """  async alarm() {
    await this.cleanupIssued();
    await this.checkMatches();"""),

    ("""  async webSocketClose() {
    this.sendQueue();
    this.checkMatches();
  }""",
     """  async webSocketClose() {
    this.sendQueue();
    await this.checkMatches();
  }"""),

    # Worker routing: /api/rematch -> Matchmaker
    ("""    if (url.pathname === "/matchmake") {
      const stub = env.MATCHMAKER.get(env.MATCHMAKER.idFromName("global"));
      return stub.fetch(request);
    }""",
     """    if (url.pathname === "/matchmake") {
      const stub = env.MATCHMAKER.get(env.MATCHMAKER.idFromName("global"));
      return stub.fetch(request);
    }
    if (url.pathname === "/api/rematch") {
      const stub = env.MATCHMAKER.get(env.MATCHMAKER.idFromName("global"));
      const inner = new URL(request.url);
      inner.pathname = "/rematch";
      return stub.fetch(new Request(inner.toString(), request));
    }"""),
])

# ----------------------------------------------------------------- index.html
patch(root / "public" / "index.html", [
    ("""      let matchId = null;
      let mmSocket = null;""",
     """      let matchId = null;
      let serverMatchId = null; // issued by the Matchmaker for ranked matches
      let mmSocket = null;"""),

    ("""        ranked = !!(opts && opts.ranked);
        expectedHumans = (opts && opts.expectedHumans) || 0;""",
     """        ranked = !!(opts && opts.ranked);
        serverMatchId = (opts && opts.matchId) || null;
        expectedHumans = (opts && opts.expectedHumans) || 0;"""),

    ("""        netConfig = { playerCount: total, cpuSlots };
        matchId = 'm' + Date.now().toString(36) + Math.random().toString(36).slice(2, 8);""",
     """        netConfig = { playerCount: total, cpuSlots };
        if (ranked && serverMatchId) {
          matchId = serverMatchId;
        } else {
          ranked = false; // no server-issued matchId: play unranked
          matchId = 'm' + Date.now().toString(36) + Math.random().toString(36).slice(2, 8);
        }"""),

    ("""      bindInstant(document.getElementById('btn-rematch'), () => {
        if (sim.mode === 'NET') {
          if (netRole === 'host') matchId = 'm' + Date.now().toString(36) + Math.random().toString(36).slice(2, 8);
          if (netClient) netClient.send({ type: 'signal', signal: 'rematch', playerCount: netConfig.playerCount, cpuSlots: netConfig.cpuSlots, matchId });
          startNetMatch();
        } else {""",
     """      bindInstant(document.getElementById('btn-rematch'), () => {
        if (sim.mode === 'NET') {
          const begin = () => {
            if (netClient) netClient.send({ type: 'signal', signal: 'rematch', playerCount: netConfig.playerCount, cpuSlots: netConfig.cpuSlots, matchId, ranked });
            startNetMatch();
          };
          if (ranked && netRole !== 'host') {
            showToast('レート戦の再戦はホストが開始します');
          } else if (ranked && matchId) {
            // Fresh server-issued matchId, chained to the match just played.
            fetch('/api/rematch', {
              method: 'POST',
              headers: { 'content-type': 'application/json' },
              body: JSON.stringify({ prevMatchId: matchId, pid: myPid })
            })
              .then((r) => r.json())
              .then((d) => {
                if (d && d.ok && d.matchId) { matchId = d.matchId; serverMatchId = d.matchId; }
                else { ranked = false; matchId = 'm' + Date.now().toString(36) + Math.random().toString(36).slice(2, 8); }
                begin();
              })
              .catch(() => {
                ranked = false;
                matchId = 'm' + Date.now().toString(36) + Math.random().toString(36).slice(2, 8);
                begin();
              });
          } else {
            if (netRole === 'host') matchId = 'm' + Date.now().toString(36) + Math.random().toString(36).slice(2, 8);
            begin();
          }
        } else {"""),

    # guest applies ranked flag from rematch signal too
    ("""          } else if (m.signal === 'rematch') {
            if (m.playerCount) netConfig = { playerCount: m.playerCount, cpuSlots: m.cpuSlots || [] };
            if (m.matchId) matchId = m.matchId;
            startNetMatch();""",
     """          } else if (m.signal === 'rematch') {
            if (m.playerCount) netConfig = { playerCount: m.playerCount, cpuSlots: m.cpuSlots || [] };
            if (m.matchId) matchId = m.matchId;
            if (typeof m.ranked === 'boolean') ranked = m.ranked;
            startNetMatch();"""),

    ("""            connectNet(room, role, { ranked: true, expectedHumans: humans });""",
     """            connectNet(room, role, { ranked: true, expectedHumans: humans, matchId: m.matchId });"""),
])

print("done")
