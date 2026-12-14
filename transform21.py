#!/usr/bin/env python3
"""Round 21: bot strength scales with the player's rating (user correction:
not fixed 1500). Bot Elo rating mirrors the player's current rating, and
AI skill scales continuously: 1300->0.55, 1500->0.67, 1800->0.85,
2000+->0.97 (MASTER is 0.94). Win/lose is roughly +-20 (K40) / +-16 (K32).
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

patch("""const BOT_PID = "bot-master"; // ranked fallback opponent, rating fixed 1500""",
"""const BOT_PID = "bot-master"; // ranked fallback opponent; rating mirrors the player's""")

patch("""    if (pid === BOT_PID) {
      return { name: "MASTER BOT", rating: 1500, games: 999, wins: 0, lastResultAt: 0 };
    }""",
"""    if (pid === BOT_PID) {
      // Placeholder; /result replaces rating with the opponent's (mirror).
      return { name: "BOT", rating: 1500, games: 999, wins: 0, lastResultAt: 0 };
    }""")

patch("""      await this.state.storage.put(seenKey, now);
      // Multiplayer Elo via pairwise decomposition, normalized by (n - 1).""",
"""      await this.state.storage.put(seenKey, now);
      // Bot mirrors the (single) human opponent's rating, so its strength
      // and the Elo stakes scale with the player instead of being fixed.
      const botRec = records.find((r) => r.pid === BOT_PID);
      if (botRec) {
        const human = records.find((r) => r.pid !== BOT_PID);
        if (human) botRec.rating = human.rating;
      }
      // Multiplayer Elo via pairwise decomposition, normalized by (n - 1).""")

patch("""        if (r.pid === BOT_PID) {
          results.push({ pid: r.pid, name: r.name, rating: 1500, delta: 0 });
          continue;
        }""",
"""        if (r.pid === BOT_PID) {
          results.push({ pid: r.pid, name: r.name, rating: r.rating, delta: 0 });
          continue;
        }""")
p.write_text(t)
print("worker ok")

# ---------------------------------------------------------------- index.html
p = root / "public" / "index.html"
t = p.read_text()

patch("""      constructor(playerIdx, difficulty = 'VETERAN') {
        this.idx = playerIdx;
        this.difficulty = difficulty;""",
"""      constructor(playerIdx, difficulty = 'VETERAN', skillOverride = null) {
        this.idx = playerIdx;
        this.difficulty = difficulty;
        this.skillOverride = skillOverride;""")

patch("""        const skill = this.difficulty === 'MASTER' ? 0.94 : this.difficulty === 'VETERAN' ? 0.68 : 0.38;""",
"""        const skill = this.skillOverride != null ? this.skillOverride
          : this.difficulty === 'MASTER' ? 0.94 : this.difficulty === 'VETERAN' ? 0.68 : 0.38;""")

patch("""      let botMatch = false; // ranked fallback vs MASTER bot (rating 1500 fixed)""",
"""      let botMatch = false; // ranked fallback vs bot; strength scales with my rating""")

patch("""        netDiff = botMatch ? 'MASTER' : null;""",
"""        netDiff = botMatch ? 'MASTER' : null;
        // Bot skill scales with the player's rating (MASTER = 0.94).
        netBotSkill = botMatch
          ? Math.max(0.4, Math.min(0.99, 0.55 + ((myRating || 1500) - 1300) * 0.0006))
          : null;""")

patch("""      let netDiff = null; // difficulty override for bot matches""",
"""      let netDiff = null; // difficulty override for bot matches
      let netBotSkill = null; // AI skill override scaled by player rating""")

patch("""        for (const slot of netConfig.cpuSlots) netAIs[slot] = new AIController(slot - 1, diff);""",
"""        for (const slot of netConfig.cpuSlots) netAIs[slot] = new AIController(slot - 1, diff, botMatch ? netBotSkill : null);""")

# wording: bot strength follows rating
t = t.replace("あと ${mmWaitLeft} 秒で MASTER bot とレート戦", "あと ${mmWaitLeft} 秒で bot とレート戦（強さはレート連動）")
t = t.replace("showToast('相手が見つからないため MASTER bot とレート戦！');",
              "showToast(`相手が見つからないため bot とレート戦！（レート ${myRating || 1500} 相当）`);")
t = t.replace("setNetStatus('<b>MASTER bot とレート戦！</b> まもなく開始します…');",
              "setNetStatus(`<b>bot とレート戦！</b>（レート ${myRating || 1500} 相当）まもなく開始します…`);")
p.write_text(t)
print("index ok")
