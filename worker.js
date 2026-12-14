// VORTEX DUEL: OVERBLADE — online backend (Cloudflare Durable Objects)
// - DuelRoom: one per room code, up to 6 players. Dumb relay: assigns slots
//   (host = P1, guests = P2..P6), forwards inputs/state/FX/signals, answers
//   pings. Game logic lives entirely on the host.
// - Matchmaker: random-match queue. Forms a match of up to 4 (closest ratings
//   to the longest-waiting player), or starts with 2-3 after a short wait.
// - Ratings: persistent Elo ratings keyed by a client-generated player id.
//   Results are reported by the match host (casual rating; no server sim),
//   but only for a matchId the Matchmaker issued to those exact participants,
//   at least MIN_MATCH_MS after issue, claimed exactly once.

const MAX_PLAYERS = 6;
const MATCH_TARGET = 4;
const MATCH_WAIT_MS = 8000;
const ROOM_CHARS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789";
const MIN_MATCH_MS = 40000; // a real first-to-3 match cannot finish faster
const ISSUED_TTL_MS = 2 * 60 * 60 * 1000;
const RESULT_MIN_INTERVAL_MS = 40000; // per-pid spacing between rated results
const BOT_PID = "bot-master"; // ranked fallback opponent; rating mirrors the player's

function json(obj, status) {
  return new Response(JSON.stringify(obj), {
    status: status || 200,
    headers: { "content-type": "application/json; charset=utf-8" },
  });
}

function roomCode() {
  let s = "";
  const buf = new Uint8Array(6);
  crypto.getRandomValues(buf);
  for (const b of buf) s += ROOM_CHARS[b % ROOM_CHARS.length];
  return s;
}

const NG_NAME_WORDS = [
  'ちんこ','ちんぽ','まんこ','きんたま','ふぐり','くりとりす','ぱいずり','ふぇら','おなにー',
  'ざーめん','せっくす','あなる','れいぷ','ちかん','ろりこん','ぺどふぃりあ','えろ',
  'しね','死ね','ころす','殺す','きちがい','きち○い','がいじ','かたわ','めくら','つんぼ',
  'にがー','くろんぼ','はんかくさい',
  'fuck','shit','bitch','dick','pussy','cock','cunt','whore','slut','porn','rape','anal','sex',
  'nigger','nigga','faggot','retard','chink','kike','spic','wetback','tranny','hentai','ecchi',
];
function normalizeNameForCheck(s) {
  return String(s || '')
    .normalize('NFKC')
    .toLowerCase()
    .replace(/[ァ-ヶ]/g, (c) => String.fromCharCode(c.charCodeAt(0) - 0x60))
    .replace(/[0@]/g, 'o').replace(/1/g, 'i').replace(/3/g, 'e')
    .replace(/4/g, 'a').replace(/5\$/g, 's').replace(/7/g, 't')
    .replace(/[^a-z0-9\u3040-\u30ff\u4e00-\u9fff]/g, '');
}
function isNgName(name) {
  const n = normalizeNameForCheck(name);
  if (!n) return false;
  return NG_NAME_WORDS.some((w) => n.includes(normalizeNameForCheck(w)));
}

function cleanName(name) {
  const s = String(name || "").replace(/[<>&"']/g, "").trim().slice(0, 16);
  if (!s || isNgName(s)) return "RONIN";
  return s;
}

function validPid(pid) {
  return /^[A-Za-z0-9-]{8,64}$/.test(pid || "");
}

// ---------------------------------------------------------------- DuelRoom
export class DuelRoom {
  constructor(state, env) {
    this.state = state;
    this.env = env;
  }

  peers() {
    return this.state.getWebSockets().filter((ws) => ws.readyState === 1);
  }

  slotOf(ws) {
    const tag = this.state.getTags(ws).find((t) => t.startsWith("slot:"));
    return tag ? Number(tag.slice(5)) : 0;
  }

  roleOf(ws) {
    return this.state.getTags(ws).includes("host") ? "host" : "guest";
  }

  roster() {
    return this.peers().map((ws) => this.slotOf(ws)).filter((s) => s > 0).sort((a, b) => a - b);
  }

  broadcast(sender, msg) {
    const text = typeof msg === "string" ? msg : JSON.stringify(msg);
    for (const ws of this.peers()) {
      if (ws !== sender) {
        try { ws.send(text); } catch (e) {}
      }
    }
  }

  broadcastAll(msg) {
    const text = typeof msg === "string" ? msg : JSON.stringify(msg);
    for (const ws of this.peers()) {
      try { ws.send(text); } catch (e) {}
    }
  }

  sendPresence() {
    const slots = this.roster();
    this.broadcastAll({ type: "presence", count: slots.length, slots });
  }

  async fetch(request) {
    const url = new URL(request.url);
    if (url.pathname !== "/ws") return new Response("not found", { status: 404 });
    if (request.headers.get("Upgrade") !== "websocket") {
      return new Response("expected websocket", { status: 426 });
    }
    const role = url.searchParams.get("role") === "guest" ? "guest" : "host";

    const pair = new WebSocketPair();
    const client = pair[0];
    const server = pair[1];

    const taken = this.roster();
    const hostTaken = role === "host" && taken.includes(1);
    let slot = 0;
    if (role === "host") slot = 1;
    else for (let s = 2; s <= MAX_PLAYERS; s++) if (!taken.includes(s)) { slot = s; break; }

    if (hostTaken || slot === 0) {
      this.state.acceptWebSocket(server, ["rejected"]);
      try {
        server.send(JSON.stringify({ type: hostTaken ? "role_taken" : "room_full" }));
      } catch (e) {}
      try { server.close(hostTaken ? 4002 : 4001, hostTaken ? "role taken" : "room full"); } catch (e) {}
      return new Response(null, { status: 101, webSocket: client });
    }

    this.state.acceptWebSocket(server, [role, "slot:" + slot]);
    try { server.send(JSON.stringify({ type: "welcome", slot, role })); } catch (e) {}
    this.sendPresence();
    return new Response(null, { status: 101, webSocket: client });
  }

  async webSocketMessage(ws, message) {
    let m = null;
    try { m = JSON.parse(message); } catch (e) {}
    if (m && m.type === "ping") {
      try { ws.send(JSON.stringify({ type: "pong", t: m.t })); } catch (e) {}
      return;
    }
    this.broadcast(ws, typeof message === "string" ? message : new TextDecoder().decode(message));
  }

  async webSocketClose(ws) {
    const slot = this.slotOf(ws);
    if (!slot) return;
    this.broadcast(ws, { type: "peer_left", slot, role: this.roleOf(ws) });
    this.sendPresence();
  }

  async webSocketError(ws) {
    const slot = this.slotOf(ws);
    if (!slot) return;
    this.broadcast(ws, { type: "peer_left", slot, role: this.roleOf(ws) });
    this.sendPresence();
  }
}

// ---------------------------------------------------------------- Ratings
export class Ratings {
  constructor(state, env) {
    this.state = state;
    this.env = env;
  }

  async getPlayer(pid, name) {
    if (pid === BOT_PID) {
      // Placeholder; /result replaces rating with the opponent's (mirror).
      return { name: "BOT", rating: 1500, games: 999, wins: 0, lastResultAt: 0 };
    }
    let p = await this.state.storage.get("p:" + pid);
    if (!p) {
      p = { name: cleanName(name), rating: 1500, games: 0, wins: 0 };
      await this.state.storage.put("p:" + pid, p);
    } else if (name && cleanName(name) !== p.name) {
      p.name = cleanName(name);
      await this.state.storage.put("p:" + pid, p);
    }
    return p;
  }

  async fetch(request) {
    const url = new URL(request.url);

    if (url.pathname === "/rating") {
      const pid = url.searchParams.get("pid");
      if (!validPid(pid)) return json({ error: "bad pid" }, 400);
      const p = await this.getPlayer(pid, url.searchParams.get("name"));
      return json({ pid, ...p });
    }

    if (url.pathname === "/leaderboard") {
      const all = await this.state.storage.list({ prefix: "p:" });
      const rows = [...all.entries()]
        .map(([key, p]) => ({ pid: key.slice(2), name: p.name, rating: p.rating, games: p.games, wins: p.wins }))
        .filter((r) => r.games > 0 && !r.pid.startsWith("test-") && r.pid !== BOT_PID)
        .sort((a, b) => b.rating - a.rating)
        .slice(0, 10);
      return json({ leaderboard: rows });
    }

    if (url.pathname === "/result" && request.method === "POST") {
      let body = null;
      try { body = await request.json(); } catch (e) {}
      if (!body || !body.matchId || !Array.isArray(body.players)) return json({ error: "bad body" }, 400);
      const players = body.players.filter((p) => validPid(p.pid) && Number.isFinite(p.score));
      const pids = new Set(players.map((p) => p.pid));
      if (players.length < 2 || players.length > MAX_PLAYERS || pids.size !== players.length) {
        return json({ error: "bad players" }, 400);
      }
      const maxScore = Math.max(...players.map((p) => p.score));
      if (maxScore < 3 || players.filter((p) => p.score === maxScore).length !== 1) {
        return json({ error: "no winner" }, 400);
      }
      const seenKey = "match:" + String(body.matchId).slice(0, 80);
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
      await this.state.storage.put(seenKey, now);
      // Bot mirrors the (single) human opponent's rating, so its strength
      // and the Elo stakes scale with the player instead of being fixed.
      const botRec = records.find((r) => r.pid === BOT_PID);
      if (botRec) {
        const human = records.find((r) => r.pid !== BOT_PID);
        if (human) botRec.rating = human.rating;
      }
      // Multiplayer Elo via pairwise decomposition, normalized by (n - 1).
      const n = records.length;
      const deltas = records.map(() => 0);
      for (let i = 0; i < n; i++) {
        for (let j = i + 1; j < n; j++) {
          const expI = 1 / (1 + Math.pow(10, (records[j].rating - records[i].rating) / 400));
          const actI = records[i].score > records[j].score ? 1 : records[i].score < records[j].score ? 0 : 0.5;
          const kI = records[i].games < 10 ? 40 : 32;
          const kJ = records[j].games < 10 ? 40 : 32;
          deltas[i] += (kI * (actI - expI)) / (n - 1);
          deltas[j] += (kJ * ((1 - actI) - (1 - expI))) / (n - 1);
        }
      }
      const results = [];
      for (let i = 0; i < n; i++) {
        const r = records[i];
        const delta = Math.round(deltas[i]);
        if (r.pid === BOT_PID) {
          results.push({ pid: r.pid, name: r.name, rating: r.rating, delta: 0 });
          continue;
        }
        r.rating += delta;
        r.games += 1;
        if (r.score === maxScore) r.wins += 1;
        await this.state.storage.put("p:" + r.pid, {
          name: r.name, rating: r.rating, games: r.games, wins: r.wins, lastResultAt: now,
        });
        results.push({ pid: r.pid, name: r.name, rating: r.rating, delta });
      }
      return json({ ok: true, results });
    }

    return json({ error: "not found" }, 404);
  }
}

// ---------------------------------------------------------------- Matchmaker
export class Matchmaker {
  constructor(state, env) {
    this.state = state;
    this.env = env;
  }

  entries() {
    return this.state.getWebSockets()
      .filter((ws) => ws.readyState === 1)
      .map((ws) => ({ ws, ...(ws.deserializeAttachment() || {}) }))
      .filter((e) => e.pid)
      .sort((a, b) => a.joinedAt - b.joinedAt);
  }

  sendQueue() {
    const list = this.entries();
    for (const e of list) {
      try { e.ws.send(JSON.stringify({ type: "queue", waiting: list.length })); } catch (err) {}
    }
  }

  async issueMatch(pids, room) {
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

    // Public room registry (only rooms whose host chose 公開 are listed).
    if (url.pathname === "/rooms" && request.method === "GET") {
      const all = await this.state.storage.list({ prefix: "room:" });
      const now = Date.now();
      const rooms = [];
      for (const [key, rec] of all) {
        if (!rec || now - rec.updatedAt > 30000) {
          await this.state.storage.delete(key);
        } else {
          rooms.push({ room: key.slice(5), hostName: rec.hostName, count: rec.count });
        }
      }
      rooms.sort((a, b) => b.count - a.count);
      return json({ rooms: rooms.slice(0, 30) });
    }
    if ((url.pathname === "/rooms/register" || url.pathname === "/rooms/unregister") &&
        request.method === "POST") {
      let body = null;
      try { body = await request.json(); } catch (e) {}
      const room = String((body && body.room) || "").toUpperCase();
      if (!/^[A-Z0-9]{4,8}$/.test(room)) return json({ error: "bad room" }, 400);
      if (url.pathname === "/rooms/unregister") {
        await this.state.storage.delete("room:" + room);
        return json({ ok: true });
      }
      const count = Math.max(1, Math.min(MAX_PLAYERS, Math.round(Number(body.count)) || 1));
      await this.state.storage.put("room:" + room, {
        hostName: cleanName(body.hostName), count, updatedAt: Date.now(),
      });
      return json({ ok: true });
    }

    if (url.pathname === "/botmatch" && request.method === "POST") {
      let body = null;
      try { body = await request.json(); } catch (e) {}
      if (!body || !validPid(body.pid)) return json({ error: "bad pid" }, 400);
      const matchId = await this.issueMatch([body.pid, BOT_PID], "bot");
      return json({ ok: true, matchId });
    }

    if (request.headers.get("Upgrade") !== "websocket") {
      return new Response("expected websocket", { status: 426 });
    }
    const pid = url.searchParams.get("pid");
    const name = cleanName(url.searchParams.get("name"));
    if (!validPid(pid)) return json({ error: "bad pid" }, 400);

    // Rating comes from the server record, never from the client.
    let rating = 1500;
    try {
      const stub = this.env.RATINGS.get(this.env.RATINGS.idFromName("global"));
      const res = await stub.fetch("http://ratings/rating?pid=" + encodeURIComponent(pid) +
        "&name=" + encodeURIComponent(name));
      const data = await res.json();
      if (data && Number.isFinite(data.rating)) rating = data.rating;
    } catch (e) {}

    // One queue slot per player: drop any previous connection.
    for (const e of this.entries()) {
      if (e.pid === pid) { try { e.ws.close(4000, "replaced"); } catch (err) {} }
    }

    const pair = new WebSocketPair();
    const client = pair[0];
    const server = pair[1];
    this.state.acceptWebSocket(server, ["queue"]);
    server.serializeAttachment({ pid, name, rating, joinedAt: Date.now() });

    this.sendQueue();
    await this.checkMatches();
    await this.state.storage.setAlarm(Date.now() + 2000);
    return new Response(null, { status: 101, webSocket: client });
  }

  async checkMatches() {
    for (;;) {
      const list = this.entries();
      if (list.length < 2) return;
      const anchor = list[0];
      const waited = Date.now() - anchor.joinedAt;
      let group = null;
      if (list.length >= MATCH_TARGET) {
        const others = list.slice(1)
          .sort((a, b) => Math.abs(a.rating - anchor.rating) - Math.abs(b.rating - anchor.rating))
          .slice(0, MATCH_TARGET - 1);
        group = [anchor, ...others];
      } else if (waited >= MATCH_WAIT_MS) {
        group = list;
      } else {
        return;
      }
      const room = roomCode();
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
      });
      this.sendQueue();
    }
  }

  async alarm() {
    await this.cleanupIssued();
    await this.checkMatches();
    if (this.entries().length > 0) {
      this.sendQueue();
      await this.state.storage.setAlarm(Date.now() + 2000);
    }
  }

  async webSocketClose() {
    this.sendQueue();
    await this.checkMatches();
  }

  async webSocketError() {
    this.sendQueue();
  }
}

// ---------------------------------------------------------------- Worker
export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === "/health") return json({ ok: true, game: "vortexduel", maxPlayers: MAX_PLAYERS });
    if (url.pathname === "/ws") {
      const room = (url.searchParams.get("room") || "").toUpperCase();
      if (!/^[A-Z0-9]{4,8}$/.test(room)) return json({ error: "bad room code" }, 400);
      const stub = env.DUEL_ROOMS.get(env.DUEL_ROOMS.idFromName(room));
      return stub.fetch(request);
    }
    if (url.pathname === "/matchmake") {
      const stub = env.MATCHMAKER.get(env.MATCHMAKER.idFromName("global"));
      return stub.fetch(request);
    }
    if (url.pathname === "/api/rooms" || url.pathname === "/api/rooms/register" ||
        url.pathname === "/api/rooms/unregister" || url.pathname === "/api/botmatch") {
      const stub = env.MATCHMAKER.get(env.MATCHMAKER.idFromName("global"));
      const inner = new URL(request.url);
      inner.pathname = url.pathname.replace("/api", "");
      return stub.fetch(new Request(inner.toString(), request));
    }
    if (url.pathname === "/api/rematch") {
      const stub = env.MATCHMAKER.get(env.MATCHMAKER.idFromName("global"));
      const inner = new URL(request.url);
      inner.pathname = "/rematch";
      return stub.fetch(new Request(inner.toString(), request));
    }
    if (url.pathname === "/api/rating" || url.pathname === "/api/leaderboard" || url.pathname === "/api/result") {
      const stub = env.RATINGS.get(env.RATINGS.idFromName("global"));
      const inner = new URL(request.url);
      inner.pathname = url.pathname.replace("/api", "");
      return stub.fetch(new Request(inner.toString(), request));
    }
    return env.ASSETS.fetch(request);
  },
};
