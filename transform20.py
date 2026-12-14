#!/usr/bin/env python3
"""Round 20: ranked bot fallback.
Random match waits 20s; if nobody comes, a rated 1v1 vs MASTER bot starts.
Bot rating is fixed at 1500 server-side (never stored, never on the
leaderboard), so farming gains shrink as the player's rating rises.
Match verification is unchanged: server-issued matchId bound to
[player pid, bot-master], 40s minimum match age, per-pid interval.
"""
import pathlib

root = pathlib.Path(__file__).parent

# ---------------------------------------------------------------- worker.js
p = root / "worker.js"
t = p.read_text()
def patch(old, new):
    global t
    assert t.count(old) == 1, (t.count(old), old[:80])
    t = t.replace(old, new)

patch("""const RESULT_MIN_INTERVAL_MS = 40000; // per-pid spacing between rated results""",
"""const RESULT_MIN_INTERVAL_MS = 40000; // per-pid spacing between rated results
const BOT_PID = "bot-master"; // ranked fallback opponent, rating fixed 1500""")

patch("""  async getPlayer(pid, name) {
    let p = await this.state.storage.get("p:" + pid);""",
"""  async getPlayer(pid, name) {
    if (pid === BOT_PID) {
      return { name: "MASTER BOT", rating: 1500, games: 999, wins: 0, lastResultAt: 0 };
    }
    let p = await this.state.storage.get("p:" + pid);""")

patch("""        .filter((r) => r.games > 0 && !r.pid.startsWith("test-"))""",
"""        .filter((r) => r.games > 0 && !r.pid.startsWith("test-") && r.pid !== BOT_PID)""")

patch("""        r.rating += delta;
        r.games += 1;
        if (r.score === maxScore) r.wins += 1;
        await this.state.storage.put("p:" + r.pid, {
          name: r.name, rating: r.rating, games: r.games, wins: r.wins, lastResultAt: now,
        });
        results.push({ pid: r.pid, name: r.name, rating: r.rating, delta });""",
"""        if (r.pid === BOT_PID) {
          results.push({ pid: r.pid, name: r.name, rating: 1500, delta: 0 });
          continue;
        }
        r.rating += delta;
        r.games += 1;
        if (r.score === maxScore) r.wins += 1;
        await this.state.storage.put("p:" + r.pid, {
          name: r.name, rating: r.rating, games: r.games, wins: r.wins, lastResultAt: now,
        });
        results.push({ pid: r.pid, name: r.name, rating: r.rating, delta });""")

patch("""    if (request.headers.get("Upgrade") !== "websocket") {
      return new Response("expected websocket", { status: 426 });
    }
    const pid = url.searchParams.get("pid");""",
"""    if (url.pathname === "/botmatch" && request.method === "POST") {
      let body = null;
      try { body = await request.json(); } catch (e) {}
      if (!body || !validPid(body.pid)) return json({ error: "bad pid" }, 400);
      const matchId = await this.issueMatch([body.pid, BOT_PID], "bot");
      return json({ ok: true, matchId });
    }

    if (request.headers.get("Upgrade") !== "websocket") {
      return new Response("expected websocket", { status: 426 });
    }
    const pid = url.searchParams.get("pid");""")

patch("""    if (url.pathname === "/api/rooms" || url.pathname === "/api/rooms/register" ||
        url.pathname === "/api/rooms/unregister") {""",
"""    if (url.pathname === "/api/rooms" || url.pathname === "/api/rooms/register" ||
        url.pathname === "/api/rooms/unregister" || url.pathname === "/api/botmatch") {""")
p.write_text(t)
print("worker ok")

# ---------------------------------------------------------------- index.html
p = root / "public" / "index.html"
t = p.read_text()

patch("""      let serverMatchId = null; // issued by the Matchmaker for ranked matches""",
"""      let serverMatchId = null; // issued by the Matchmaker for ranked matches
      let botMatch = false; // ranked fallback vs MASTER bot (rating 1500 fixed)
      let netDiff = null; // difficulty override for bot matches""")

patch("""        netRole = null; netRoom = null; remoteInputs = {}; lastInputs = {}; presenceSlots = []; mySlot = 1; netConfig = { playerCount: 2, cpuSlots: [] }; netAIs = {}; ranked = false; expectedHumans = 0; autoStarted = false; slotPids = {}; slotStats = {}; netStatsList = null;""",
"""        netRole = null; netRoom = null; remoteInputs = {}; lastInputs = {}; presenceSlots = []; mySlot = 1; netConfig = { playerCount: 2, cpuSlots: [] }; netAIs = {}; ranked = false; expectedHumans = 0; autoStarted = false; slotPids = {}; slotStats = {}; netStatsList = null; botMatch = false; netDiff = null;""")

patch("""        serverMatchId = (opts && opts.matchId) || null;""",
"""        serverMatchId = (opts && opts.matchId) || null;
        botMatch = !!(opts && opts.botMatch);""")

# auto-start bot match once connected as host
patch("""          presenceSlots = m.slots || [];
          if (netRole === 'host') {""",
"""          presenceSlots = m.slots || [];
          if (netRole === 'host' && botMatch && !autoStarted) {
            autoStarted = true;
            setNetStatus('<b>MASTER bot とレート戦！</b> まもなく開始します…');
            setTimeout(() => { if (netRole === 'host' && sim.mode !== 'NET') startHostMatch(); }, 700);
          }
          if (netRole === 'host') {""")

patch("""        const humans = presenceSlots.length ? presenceSlots : [1];
        const total = Math.min(6, cpuFill ? Math.max(4, humans.length) : humans.length);
        const cpuSlots = [];
        for (let s = 1; s <= total; s++) if (!humans.includes(s)) cpuSlots.push(s);""",
"""        const humans = presenceSlots.length ? presenceSlots : [1];
        const total = botMatch ? 2 : Math.min(6, cpuFill ? Math.max(4, humans.length) : humans.length);
        const cpuSlots = [];
        for (let s = 1; s <= total; s++) if (!humans.includes(s)) cpuSlots.push(s);
        netDiff = botMatch ? 'MASTER' : null;""")

patch("""        netClient.send({ type: 'signal', signal: 'start', diff: selectedDiff, playerCount: total, cpuSlots, matchId, ranked, statsList: netStatsList });""",
"""        netClient.send({ type: 'signal', signal: 'start', diff: netDiff || selectedDiff, playerCount: total, cpuSlots, matchId, ranked, statsList: netStatsList });""")

patch("""        netAIs = {};
        for (const slot of netConfig.cpuSlots) netAIs[slot] = new AIController(slot - 1, selectedDiff);
        sim.resetMatch('NET', selectedDiff, netConfig.playerCount, netStatsList);""",
"""        netAIs = {};
        const diff = netDiff || selectedDiff;
        for (const slot of netConfig.cpuSlots) netAIs[slot] = new AIController(slot - 1, diff);
        sim.resetMatch('NET', diff, netConfig.playerCount, netStatsList);""")

patch("""      function reportResult() {
        const players = [];""",
"""      function reportResult() {
        if (botMatch) {
          if (!matchId) return;
          const players = [
            { pid: myPid, score: sim.scores[0] },
            { pid: 'bot-master', score: sim.scores[1] },
          ];
          fetch('/api/result', {
            method: 'POST',
            headers: { 'content-type': 'application/json' },
            body: JSON.stringify({ matchId, players })
          })
            .then((r) => r.json())
            .then((d) => { if (d && d.ok) applyRatingResults(d.results); })
            .catch(() => {});
          return;
        }
        const players = [];""")

# matchmaking: 20s countdown, then bot fallback
patch("""      function stopMatchmaking() {
        if (mmSocket) { try { mmSocket.close(); } catch (e) {} mmSocket = null; }""",
"""      let mmTimer = null;
      function stopMatchmaking() {
        if (mmTimer) { clearInterval(mmTimer); mmTimer = null; }
        if (mmSocket) { try { mmSocket.close(); } catch (e) {} mmSocket = null; }""")

patch("""        const mmStatus = document.getElementById('mm-status');
        mmStatus.innerHTML = '対戦相手を探しています <span class="wait-dots"><span></span><span></span><span></span></span>';""",
"""        const mmStatus = document.getElementById('mm-status');
        let mmWaitLeft = 20;
        let mmWaiting = 0;
        const mmRender = () => {
          mmStatus.innerHTML = `対戦相手を探しています（待機中 ${mmWaiting} 人）あと ${mmWaitLeft} 秒で MASTER bot とレート戦 <span class="wait-dots"><span></span><span></span><span></span></span>`;
        };
        mmRender();
        if (mmTimer) clearInterval(mmTimer);
        mmTimer = setInterval(() => {
          mmWaitLeft -= 1;
          if (mmWaitLeft > 0) { mmRender(); return; }
          clearInterval(mmTimer); mmTimer = null;
          fetch('/api/botmatch', {
            method: 'POST',
            headers: { 'content-type': 'application/json' },
            body: JSON.stringify({ pid: myPid })
          })
            .then((r) => r.json())
            .then((d) => {
              if (!mmSocket) return; // cancelled meanwhile
              if (d && d.ok && d.matchId) {
                stopMatchmaking();
                showToast('相手が見つからないため MASTER bot とレート戦！');
                const chars = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789';
                let code = '';
                for (let i = 0; i < 6; i++) code += chars[Math.floor(Math.random() * chars.length)];
                connectNet(code, 'host', { ranked: true, expectedHumans: 1, matchId: d.matchId, botMatch: true });
              } else {
                showToast('bot戦の開始に失敗しました', true);
                stopMatchmaking();
              }
            })
            .catch(() => { showToast('bot戦の開始に失敗しました', true); stopMatchmaking(); });
        }, 1000);""")

patch("""          if (m.type === 'queue') {
            mmStatus.innerHTML = `対戦相手を探しています（待機中 ${Number(m.waiting) || 0} 人） <span class="wait-dots"><span></span><span></span><span></span></span>`;
          }""",
"""          if (m.type === 'queue') {
            mmWaiting = Number(m.waiting) || 0;
            mmRender();
          }""")

p.write_text(t)
print("index ok")
