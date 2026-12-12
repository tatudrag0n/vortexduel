#!/usr/bin/env python3
"""Round 14: procedural BGM + stat allocation (ステ振り).
- SoundEngine: chiptune loop (lead/bass/hat/kick), title/fight intensity.
- Stats: 10 points over 攻撃/速度/体力/パリィ/ダッシュ (0-5 each, base 2).
  Per-fighter multipliers in the deterministic sim; ride snapshots via the
  players array. Online: hello carries stats, host sanitizes and distributes
  statsList in start/rematch signals. CPU = balanced default.
"""
import pathlib

root = pathlib.Path(__file__).parent
path = root / "public" / "index.html"
text = path.read_text()

def patch(old, new):
    global text
    assert text.count(old) == 1, f"count={text.count(old)} for {old[:80]!r}"
    text = text.replace(old, new)

# --------------------------------------------------------------- CSS + panel
patch("""    #leaderboard { margin-top: 12px; font-size: 12px; color: var(--muted); font-family: 'Noto Sans JP', sans-serif; }""",
"""    #leaderboard { margin-top: 12px; font-size: 12px; color: var(--muted); font-family: 'Noto Sans JP', sans-serif; }
    .stat-row { display: grid; grid-template-columns: 86px 34px 1fr 34px 44px; align-items: center; gap: 8px; margin: 6px 0; font-family: 'Noto Sans JP', sans-serif; }
    .stat-row .stat-name { font-size: 13px; font-weight: 700; text-align: left; }
    .stat-row .stat-name small { display: block; font-size: 10px; font-weight: 400; color: var(--muted); }
    .stat-btn { height: 34px; font-size: 18px; font-weight: 900; color: var(--text, #fff); background: rgba(255,255,255,.08); border: 2px solid rgba(255,255,255,.25); cursor: pointer; }
    .stat-btn:disabled { opacity: .3; cursor: default; }
    .stat-pips { font-size: 17px; letter-spacing: 4px; text-align: center; color: var(--gold); }
    .stat-pips .off { color: rgba(255,255,255,.22); }
    .stat-val { font-size: 12px; color: var(--muted); text-align: right; }
    .preset-btn { padding: 6px 12px; font-size: 12px; font-weight: 700; color: var(--text, #fff); background: rgba(255,255,255,.08); border: 2px solid rgba(255,255,255,.25); cursor: pointer; font-family: 'Noto Sans JP', sans-serif; }""")

patch("""        <div class="online-panel" id="online-panel">""",
"""        <div class="online-panel" id="stat-panel">
          <h2>⚔ ステ振り / STATS</h2>
          <p>10ポイントを5つのステータスに振り分け（各0〜5、初期値2）。オンラインでも自分の振りのまま戦えます。</p>
          <div id="stat-rows"></div>
          <div class="net-row" style="justify-content:center; align-items:center; gap:8px; margin-top:10px; flex-wrap:wrap;">
            <span id="stat-remaining" style="font-size:13px; font-weight:700;"></span>
            <button class="preset-btn" data-preset="balance">バランス</button>
            <button class="preset-btn" data-preset="attack">攻撃特化</button>
            <button class="preset-btn" data-preset="speed">速度特化</button>
            <button class="preset-btn" data-preset="guard">守り</button>
            <button class="preset-btn" data-preset="parry">パリィ職人</button>
          </div>
        </div>

        <div class="online-panel" id="online-panel">""")

# ------------------------------------------------------------------- BGM
patch("""    class SoundEngine {
      constructor() {
        this.ctx = null;
        this.muted = false;
      }""",
"""    class SoundEngine {
      constructor() {
        this.ctx = null;
        this.muted = false;
        this.bgmTimer = null;
        this.bgmStep = 0;
        this.bgmNextTime = 0;
        this.bgmMode = 'title'; // 'title' | 'fight'
        this.bgmGain = null;
      }""")

patch("""      toggleMute() {
        this.muted = !this.muted;
        if (!this.muted) this.unlock();
        return this.muted;
      }""",
"""      toggleMute() {
        this.muted = !this.muted;
        if (!this.muted) { this.unlock(); this.startBgm(); }
        else this.stopBgm();
        return this.muted;
      }

      // Procedural chiptune loop: square lead + triangle bass + noise hat +
      // sine kick over Am-F-C-G. Title = sparse/slow, fight = full/fast.
      setBgmMode(mode) { this.bgmMode = mode; }

      startBgm() {
        if (this.muted || !this.ctx || this.bgmTimer) return;
        try {
          if (!this.bgmGain) {
            this.bgmGain = this.ctx.createGain();
            this.bgmGain.gain.value = 0.55;
            this.bgmGain.connect(this.ctx.destination);
          }
          this.bgmStep = 0;
          this.bgmNextTime = this.ctx.currentTime + 0.06;
          this.bgmTimer = setInterval(() => this.scheduleBgm(), 90);
        } catch (e) {}
      }

      stopBgm() {
        if (this.bgmTimer) { clearInterval(this.bgmTimer); this.bgmTimer = null; }
      }

      bgmNote(midi, time, dur, type, gainVal) {
        const osc = this.ctx.createOscillator();
        const gain = this.ctx.createGain();
        osc.type = type;
        osc.frequency.value = 440 * Math.pow(2, (midi - 69) / 12);
        gain.gain.setValueAtTime(gainVal, time);
        gain.gain.exponentialRampToValueAtTime(0.001, time + dur);
        osc.connect(gain);
        gain.connect(this.bgmGain);
        osc.start(time);
        osc.stop(time + dur + 0.02);
      }

      bgmHat(time, gainVal) {
        const len = Math.floor(this.ctx.sampleRate * 0.03);
        const buf = this.ctx.createBuffer(1, len, this.ctx.sampleRate);
        const data = buf.getChannelData(0);
        for (let i = 0; i < len; i++) data[i] = (Math.random() * 2 - 1) * (1 - i / len);
        const src = this.ctx.createBufferSource();
        src.buffer = buf;
        const filter = this.ctx.createBiquadFilter();
        filter.type = 'highpass';
        filter.frequency.value = 7000;
        const gain = this.ctx.createGain();
        gain.gain.value = gainVal;
        src.connect(filter);
        filter.connect(gain);
        gain.connect(this.bgmGain);
        src.start(time);
      }

      scheduleBgm() {
        if (!this.ctx || this.ctx.state !== 'running') return;
        const LEAD = [
          69,0,72,0,76,0,72,74, 76,0,0,74,72,0,69,0,
          69,0,72,0,77,0,76,74, 72,0,74,0,69,0,0,0,
          72,0,76,0,79,0,76,74, 72,0,0,74,76,0,74,72,
          74,0,71,0,74,0,79,0, 76,0,74,72,74,0,0,0
        ];
        const ROOTS = [45, 41, 48, 43]; // A2 F2 C3 G2
        const fight = this.bgmMode === 'fight';
        const stepDur = 60 / (fight ? 140 : 104) / 4; // 16th notes
        while (this.bgmNextTime < this.ctx.currentTime + 0.28) {
          const step = this.bgmStep % 64;
          const bar = Math.floor(step / 16);
          const inBar = step % 16;
          const t = this.bgmNextTime;
          const lead = LEAD[step];
          if (lead && (fight || inBar % 2 === 0)) {
            this.bgmNote(lead, t, stepDur * 1.8, 'square', fight ? 0.045 : 0.038);
          }
          if (inBar % 2 === 0) {
            const bassNote = ROOTS[bar] + (inBar === 8 ? 12 : 0);
            this.bgmNote(bassNote, t, stepDur * 1.9, 'triangle', 0.11);
          }
          if (fight) {
            if (inBar % 4 === 0) this.bgmNote(36, t, 0.12, 'sine', 0.16);
            if (inBar % 2 === 1) this.bgmHat(t, inBar % 4 === 3 ? 0.03 : 0.018);
          } else if (inBar % 8 === 4) {
            this.bgmHat(t, 0.012);
          }
          this.bgmStep++;
          this.bgmNextTime += stepDur;
        }
      }""")

# ------------------------------------------------------------- stat helpers
patch("""    function fighterStyle(id) { return FIGHTERS[((id || 1) - 1) % FIGHTERS.length]; }""",
"""    function fighterStyle(id) { return FIGHTERS[((id || 1) - 1) % FIGHTERS.length]; }

    // Stat allocation: 10 points over 5 stats (0-5 each, base 2 = neutral).
    const STAT_DEFS = [
      { key: 'atk', label: '攻撃', desc: '斬撃ダメージ', fmt: (v) => '×' + (1 + (v - 2) * 0.09).toFixed(2) },
      { key: 'spd', label: '速度', desc: '移動速度', fmt: (v) => '×' + (1 + (v - 2) * 0.07).toFixed(2) },
      { key: 'vit', label: '体力', desc: '最大HP', fmt: (v) => String(Math.round(100 * (1 + (v - 2) * 0.12))) },
      { key: 'pry', label: 'パリィ', desc: '受付時間', fmt: (v) => '×' + (1 + (v - 2) * 0.18).toFixed(2) },
      { key: 'dsh', label: 'ダッシュ', desc: '回復速度', fmt: (v) => '×' + (1 / (1 - (v - 2) * 0.12)).toFixed(2) }
    ];
    const STAT_POOL = 10;
    const DEFAULT_STATS = { atk: 2, spd: 2, vit: 2, pry: 2, dsh: 2 };
    function sanitizeStats(s) {
      if (!s || typeof s !== 'object') return { ...DEFAULT_STATS };
      const out = {};
      let sum = 0;
      for (const d of STAT_DEFS) {
        const v = Math.round(Number(s[d.key]));
        if (!Number.isFinite(v) || v < 0 || v > 5) return { ...DEFAULT_STATS };
        out[d.key] = v;
        sum += v;
      }
      return sum <= STAT_POOL ? out : { ...DEFAULT_STATS };
    }
    function statMults(s) {
      const st = sanitizeStats(s);
      return {
        atk: 1 + (st.atk - 2) * 0.09,
        spd: 1 + (st.spd - 2) * 0.07,
        vit: 1 + (st.vit - 2) * 0.12,
        pry: 1 + (st.pry - 2) * 0.18,
        dsh: 1 - (st.dsh - 2) * 0.12 // multiplies dash cooldown (lower = faster)
      };
    }""")

# ------------------------------------------------------------------- sim
patch("""      resetMatch(mode, difficulty = 'VETERAN', playerCount = 2) {
        this.mode = mode;
        this.aiDifficulty = difficulty;
        this.playerCount = Math.max(2, Math.min(6, playerCount || 2));""",
"""      resetMatch(mode, difficulty = 'VETERAN', playerCount = 2, statsList = null) {
        this.mode = mode;
        this.aiDifficulty = difficulty;
        this.playerCount = Math.max(2, Math.min(6, playerCount || 2));
        this.statList = [];
        for (let i = 0; i < this.playerCount; i++) {
          this.statList.push(sanitizeStats(statsList && statsList[i]));
        }""")

patch("""          this.players.push(this.createFighter(i + 1, x, ARENA.FLOOR - CFG.PLAYER_R, x <= ARENA.WIDTH * 0.5 ? 1 : -1));""",
"""          this.players.push(this.createFighter(i + 1, x, ARENA.FLOOR - CFG.PLAYER_R, x <= ARENA.WIDTH * 0.5 ? 1 : -1, this.statList && this.statList[i]));""")

patch("""      createFighter(id, x, y, facing) {
        return {
          id,
          x,
          y,
          vx: 0,
          vy: 0,
          facing,
          hp: 100,
          maxHp: 100,""",
"""      createFighter(id, x, y, facing, stats) {
        const st = sanitizeStats(stats);
        const mults = statMults(st);
        const maxHp = Math.round(100 * mults.vit);
        return {
          id,
          x,
          y,
          vx: 0,
          vy: 0,
          facing,
          stats: st,
          mults,
          hp: maxHp,
          maxHp,""")

patch("""          playerCount: this.playerCount,
          frame: this.frame,""",
"""          playerCount: this.playerCount,
          statList: this.statList,
          frame: this.frame,""")

patch("""          if (p.dashRechargeTimer >= CFG.DASH_COOLDOWN) {""",
"""          if (p.dashRechargeTimer >= CFG.DASH_COOLDOWN * (p.mults ? p.mults.dsh : 1)) {""")

patch("""          p.parryTimer = CFG.PARRY_ACTIVE;""",
"""          p.parryTimer = CFG.PARRY_ACTIVE * (p.mults ? p.mults.pry : 1);""")

patch("""          const targetVx = p.hitstunTimer > 0 ? p.vx * 0.94 : dirX * CFG.MOVE_SPEED * moveMult;""",
"""          const targetVx = p.hitstunTimer > 0 ? p.vx * 0.94 : dirX * CFG.MOVE_SPEED * moveMult * (p.mults ? p.mults.spd : 1);""")

patch("""      applyDamage(victim, attacker, amount, knockVx, knockVy) {
        if (victim.hp <= 0) return;""",
"""      applyDamage(victim, attacker, amount, knockVx, knockVy) {
        if (victim.hp <= 0) return;
        amount = Math.max(1, Math.round(amount * (attacker && attacker.mults ? attacker.mults.atk : 1)));""")

# --------------------------------------------------------------- client state
patch("""      let matchId = null;
      let serverMatchId = null; // issued by the Matchmaker for ranked matches""",
"""      let matchId = null;
      let serverMatchId = null; // issued by the Matchmaker for ranked matches
      let slotStats = {}; // host: slot -> sanitized stats from hello
      let netStatsList = null; // stats per slot for the current net match
      let myStats = sanitizeStats(JSON.parse(localStorage.getItem('vd_stats') || 'null'));""")

patch("""        netRole = null; netRoom = null; remoteInputs = {}; lastInputs = {}; presenceSlots = []; mySlot = 1; netConfig = { playerCount: 2, cpuSlots: [] }; netAIs = {}; ranked = false; expectedHumans = 0; autoStarted = false; slotPids = {};""",
"""        netRole = null; netRoom = null; remoteInputs = {}; lastInputs = {}; presenceSlots = []; mySlot = 1; netConfig = { playerCount: 2, cpuSlots: [] }; netAIs = {}; ranked = false; expectedHumans = 0; autoStarted = false; slotPids = {}; slotStats = {}; netStatsList = null;""")

# hello carries stats (both send sites)
assert text.count("signal: 'hello', slot: mySlot, pid: myPid, name: myName") == 2
text = text.replace(
    "signal: 'hello', slot: mySlot, pid: myPid, name: myName",
    "signal: 'hello', slot: mySlot, pid: myPid, name: myName, stats: myStats")

patch("""          if (netRole === 'host') slotPids[1] = myPid;""",
"""          if (netRole === 'host') { slotPids[1] = myPid; slotStats[1] = myStats; }""")

patch("""          } else if (m.signal === 'hello') {
            if (m.slot && m.pid) slotPids[m.slot] = m.pid;""",
"""          } else if (m.signal === 'hello') {
            if (m.slot && m.pid) slotPids[m.slot] = m.pid;
            if (m.slot) slotStats[m.slot] = sanitizeStats(m.stats);""")

# start / rematch signals carry statsList; guests adopt it
patch("""            netConfig = { playerCount: m.playerCount || 2, cpuSlots: m.cpuSlots || [] };
            if (m.matchId) matchId = m.matchId;
            if (typeof m.ranked === 'boolean') ranked = m.ranked;""",
"""            netConfig = { playerCount: m.playerCount || 2, cpuSlots: m.cpuSlots || [] };
            if (m.matchId) matchId = m.matchId;
            if (typeof m.ranked === 'boolean') ranked = m.ranked;
            if (Array.isArray(m.statsList)) netStatsList = m.statsList;""")

patch("""            if (m.playerCount) netConfig = { playerCount: m.playerCount, cpuSlots: m.cpuSlots || [] };
            if (m.matchId) matchId = m.matchId;
            if (typeof m.ranked === 'boolean') ranked = m.ranked;
            startNetMatch();""",
"""            if (m.playerCount) netConfig = { playerCount: m.playerCount, cpuSlots: m.cpuSlots || [] };
            if (m.matchId) matchId = m.matchId;
            if (typeof m.ranked === 'boolean') ranked = m.ranked;
            if (Array.isArray(m.statsList)) netStatsList = m.statsList;
            startNetMatch();""")

patch("""        sim.resetMatch('NET', selectedDiff, netConfig.playerCount);""",
"""        sim.resetMatch('NET', selectedDiff, netConfig.playerCount, netStatsList);
        sound.setBgmMode('fight');
        sound.startBgm();""")

patch("""        netConfig = { playerCount: total, cpuSlots };""",
"""        netConfig = { playerCount: total, cpuSlots };
        netStatsList = [];
        for (let s = 1; s <= total; s++) {
          netStatsList.push(cpuSlots.includes(s) ? { ...DEFAULT_STATS } : sanitizeStats(slotStats[s] || (s === 1 ? myStats : null)));
        }""")

patch("""        netClient.send({ type: 'signal', signal: 'start', diff: selectedDiff, playerCount: total, cpuSlots, matchId, ranked });""",
"""        netClient.send({ type: 'signal', signal: 'start', diff: selectedDiff, playerCount: total, cpuSlots, matchId, ranked, statsList: netStatsList });""")

patch("""            if (netClient) netClient.send({ type: 'signal', signal: 'rematch', playerCount: netConfig.playerCount, cpuSlots: netConfig.cpuSlots, matchId, ranked });""",
"""            if (netClient) netClient.send({ type: 'signal', signal: 'rematch', playerCount: netConfig.playerCount, cpuSlots: netConfig.cpuSlots, matchId, ranked, statsList: netStatsList });""")

# offline launch: P1 uses myStats, 2P both use myStats (fair), CPU default
patch("""        aiP2 = aiRoster[1] || new AIController(1, selectedDiff);
        sim.resetMatch(mode, selectedDiff, n);""",
"""        aiP2 = aiRoster[1] || new AIController(1, selectedDiff);
        const statsList = [];
        for (let i = 0; i < n; i++) {
          statsList.push(i === 0 || mode === '2P' ? myStats : { ...DEFAULT_STATS });
        }
        sim.resetMatch(mode, selectedDiff, n, statsList);
        sound.setBgmMode('fight');
        sound.startBgm();""")

patch("""        sim.resetMatch('ATTRACT', 'VETERAN');
        renderer.resetFX(sim);

        overlayTitle.classList.remove('hidden');""",
"""        sim.resetMatch('ATTRACT', 'VETERAN');
        renderer.resetFX(sim);
        sound.setBgmMode('title');

        overlayTitle.classList.remove('hidden');""")

# --------------------------------------------------------------- stat UI wiring
patch("""      bindInstant(document.getElementById('btn-vs-cpu'), () => launchMatch('1P'));""",
"""      // Stat allocation UI
      const STAT_PRESETS = {
        balance: { atk: 2, spd: 2, vit: 2, pry: 2, dsh: 2 },
        attack: { atk: 5, spd: 2, vit: 1, pry: 0, dsh: 2 },
        speed: { atk: 1, spd: 5, vit: 1, pry: 1, dsh: 2 },
        guard: { atk: 1, spd: 1, vit: 4, pry: 4, dsh: 0 },
        parry: { atk: 2, spd: 1, vit: 1, pry: 5, dsh: 1 }
      };
      function renderStatPanel() {
        const rows = document.getElementById('stat-rows');
        if (!rows) return;
        const used = STAT_DEFS.reduce((a, d) => a + myStats[d.key], 0);
        rows.innerHTML = STAT_DEFS.map((d) => {
          const v = myStats[d.key];
          const pips = '●'.repeat(v) + '<span class="off">' + '●'.repeat(5 - v) + '</span>';
          return `<div class="stat-row">
            <div class="stat-name">${d.label}<small>${d.desc}</small></div>
            <button class="stat-btn" data-stat="${d.key}" data-dir="-1" ${v <= 0 ? 'disabled' : ''}>−</button>
            <div class="stat-pips">${pips}</div>
            <button class="stat-btn" data-stat="${d.key}" data-dir="1" ${v >= 5 || used >= STAT_POOL ? 'disabled' : ''}>＋</button>
            <div class="stat-val">${d.fmt(v)}</div>
          </div>`;
        }).join('');
        document.getElementById('stat-remaining').textContent =
          used >= STAT_POOL ? '振り分け完了' : `残り ${STAT_POOL - used} ポイント`;
        rows.querySelectorAll('.stat-btn').forEach((btn) => {
          btn.addEventListener('click', () => {
            const key = btn.dataset.stat;
            const dir = Number(btn.dataset.dir);
            const next = { ...myStats, [key]: myStats[key] + dir };
            if (next[key] < 0 || next[key] > 5) return;
            if (STAT_DEFS.reduce((a, d) => a + next[d.key], 0) > STAT_POOL) return;
            myStats = next;
            localStorage.setItem('vd_stats', JSON.stringify(myStats));
            sound.unlock();
            sound.startBgm();
            renderStatPanel();
          });
        });
      }
      document.querySelectorAll('.preset-btn').forEach((btn) => {
        btn.addEventListener('click', () => {
          myStats = { ...STAT_PRESETS[btn.dataset.preset] };
          localStorage.setItem('vd_stats', JSON.stringify(myStats));
          sound.unlock();
          sound.startBgm();
          renderStatPanel();
        });
      });
      renderStatPanel();
      document.addEventListener('pointerdown', () => { sound.unlock(); sound.startBgm(); }, { once: true });

      bindInstant(document.getElementById('btn-vs-cpu'), () => launchMatch('1P'));""")

path.write_text(text)
print("transform14 ok")
