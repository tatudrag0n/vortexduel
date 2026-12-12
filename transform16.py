#!/usr/bin/env python3
"""Round 16: CPU no longer stalls.
- Core physics: enforce minimum |vy| so a horizontal core at the ceiling
  always curves back into reachable space (deterministic, sim-side).
- AI: own core -> pressure the enemy instead of standing at home point;
  high core -> predicted intercept point (wall-bounce simulation);
  idle watchdog patrol so it never just stands still.
"""
import pathlib

p = pathlib.Path(__file__).parent / "public" / "index.html"
t = p.read_text()

def patch(old, new):
    global t
    assert t.count(old) == 1, (t.count(old), old[:80])
    t = t.replace(old, new)

# Core anti-stall: minimum vertical speed, magnitude preserved.
patch("""        if (bounced) {
          this.shake = Math.max(this.shake, 3 + c.tier * 1.5);
        }""",
"""        if (bounced) {
          this.shake = Math.max(this.shake, 3 + c.tier * 1.5);
        }

        // Anti-stall: a near-horizontal core would bounce at the ceiling
        // forever, out of everyone's reach. Guarantee enough vertical
        // speed to bring it back into play (total speed preserved).
        if (Math.abs(c.vy) < 150) {
          c.vy = (c.y < ARENA.HEIGHT * 0.5 ? 1 : -1) * 150;
          const rest = Math.sqrt(Math.max(0, c.speed * c.speed - c.vy * c.vy));
          c.vx = (c.vx < 0 ? -1 : 1) * rest;
        }""")

# AI target selection rewrite
patch("""        // Intercept Plasma Core if neutral or owned by enemy
        const targetX = (c.owner !== me.id) ? c.x : (ARENA.WIDTH * 0.5 + (me.x < ARENA.WIDTH * 0.5 ? -180 : 180));
        const targetY = (c.owner !== me.id) ? c.y : ARENA.FLOOR - 40;

        const moveLeft = targetX < me.x - 24;
        const moveRight = targetX > me.x + 24;
        const needJump = targetY < me.y - 55 && me.jumpsLeft > 0 && me.vy > -120;
        const wantDash = Math.abs(targetX - me.x) > 260 && me.dashCharges > 0 && Math.random() < 0.03 * skill;
        const startSlash = distCore < 115 && (c.owner !== me.id || Math.random() < 0.15);""",
"""        // Pick a target. Own core: pressure the enemy (keep mid spacing)
        // instead of standing at a home point. Enemy/neutral core: run to
        // the predicted intercept point, simulating wall bounces, so a
        // core bouncing high up still gets chased where it will come down.
        let targetX, targetY;
        const coreComingBack = c.owner === me.id &&
          Math.sign(c.vx) === Math.sign(me.x - c.x) && distCore < 300;
        if (c.owner === me.id && !coreComingBack) {
          const side = me.x < enemy.x ? -1 : 1;
          targetX = enemy.x + side * 175;
          targetY = enemy.y;
        } else {
          let px = c.x, py = c.y, pvx = c.vx, pvy = c.vy;
          targetX = c.x; targetY = c.y;
          const step = 1 / 30;
          for (let i = 0; i < 36; i++) {
            px += pvx * step; py += pvy * step;
            if (px < ARENA.LEFT_WALL + CFG.CORE_R) { px = ARENA.LEFT_WALL + CFG.CORE_R; pvx = Math.abs(pvx); }
            if (px > ARENA.RIGHT_WALL - CFG.CORE_R) { px = ARENA.RIGHT_WALL - CFG.CORE_R; pvx = -Math.abs(pvx); }
            if (py < ARENA.CEILING + CFG.CORE_R) { py = ARENA.CEILING + CFG.CORE_R; pvy = Math.abs(pvy); }
            if (py > ARENA.FLOOR - CFG.CORE_R) { py = ARENA.FLOOR - CFG.CORE_R; pvy = -Math.abs(pvy); }
            targetX = px; targetY = py;
            if (py > 300) break; // reachable height: intercept here
          }
        }

        let moveLeft = targetX < me.x - 24;
        let moveRight = targetX > me.x + 24;
        const needJump = targetY < me.y - 55 && me.jumpsLeft > 0 && me.vy > -120;
        const wantDash = Math.abs(targetX - me.x) > 260 && me.dashCharges > 0 && Math.random() < 0.03 * skill;
        const distEnemy = Math.hypot(enemy.x - me.x, enemy.y - me.y);
        const startSlash = (distCore < 115 && (c.owner !== me.id || coreComingBack)) ||
          (c.owner === me.id && distEnemy < 95); // melee pressure while core is ours

        // Idle watchdog: never just stand still. Patrol toward the enemy.
        if (!moveLeft && !moveRight && !needJump && !startSlash && me.grounded) {
          this.idleFrames = (this.idleFrames || 0) + 1;
          if (this.idleFrames > 24) {
            if (enemy.x < me.x - 60) moveLeft = true;
            else if (enemy.x > me.x + 60) moveRight = true;
            else if ((this.idleFrames >> 5) % 2 === 0) moveLeft = true;
            else moveRight = true;
          }
        } else {
          this.idleFrames = 0;
        }""")

p.write_text(t)
print("transform16 ok")
