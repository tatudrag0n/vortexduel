#!/usr/bin/env python3
"""Round 17: CPU melee defense. It used to ignore an opponent who ignores
the core and just rushes in slashing: no parry vs melee, no spacing.
Now: parry/dash-away on enemy slash/charge/dash-in, keep spacing when the
enemy is glued to it, and punish whiffed slashes.
"""
import pathlib

p = pathlib.Path(__file__).parent / "public" / "index.html"
t = p.read_text()

def patch(old, new):
    global t
    assert t.count(old) == 1, (t.count(old), old[:80])
    t = t.replace(old, new)

patch("""        // Pick a target. Own core: pressure the enemy (keep mid spacing)""",
"""        // Melee defense: an opponent who ignores the core and rushes in
        // slashing must be answered, not walked into.
        const distEnemy = Math.hypot(enemy.x - me.x, enemy.y - me.y);
        const awayLeft = enemy.x > me.x;
        const enemyDashingIn = enemy.dashTimer > 0 &&
          Math.sign(enemy.dashVx) === Math.sign(me.x - enemy.x);
        if (distEnemy < 180 && (enemy.slashTimer > 0 || enemy.charging || enemyDashingIn)) {
          if (me.parryTimer <= 0 && me.parryRecovery <= 0 && Math.random() < skill * skill * 0.45) {
            return { left: awayLeft, right: !awayLeft, up: false, down: false,
                     slash: false, parry: true, dash: false, overdrive: false };
          }
          if (me.dashCharges > 0 && Math.random() < skill * skill * 0.16) {
            return { left: awayLeft, right: !awayLeft, up: false, down: false,
                     slash: false, parry: false, dash: true, overdrive: false };
          }
        }

        // Pick a target. Own core: pressure the enemy (keep mid spacing)""")

patch("""        const distEnemy = Math.hypot(enemy.x - me.x, enemy.y - me.y);
        const startSlash = (distCore < 115 && (c.owner !== me.id || coreComingBack)) ||
          (c.owner === me.id && distEnemy < 95); // melee pressure while core is ours""",
"""        let startSlash = (distCore < 115 && (c.owner !== me.id || coreComingBack)) ||
          (c.owner === me.id && distEnemy < 95); // melee pressure while core is ours
        // Punish a whiffed enemy slash.
        if (enemy.slashCooldown > 0.12 && enemy.slashTimer <= 0 && distEnemy < 145 &&
            me.slashCooldown <= 0 && Math.random() < skill) {
          startSlash = true;
          moveLeft = enemy.x < me.x - 10;
          moveRight = enemy.x > me.x + 10;
        }
        // Spacing: if the enemy is glued to us and the core is not right
        // here to hit, back off instead of eating free slashes.
        if (distEnemy < 118 && distCore > 135 && !startSlash) {
          const cornered = awayLeft ? me.x < ARENA.LEFT_WALL + 90 : me.x > ARENA.RIGHT_WALL - 90;
          moveLeft = awayLeft && !cornered;
          moveRight = !awayLeft && !cornered;
          if (cornered && me.grounded) jumpNow = true;
        }""")

patch("""        const needJump = targetY < me.y - 55 && me.jumpsLeft > 0 && me.vy > -120;""",
"""        const needJump = targetY < me.y - 55 && me.jumpsLeft > 0 && me.vy > -120;
        let jumpNow = needJump;""")

patch("""          up: needJump,""",
"""          up: jumpNow,""")

p.write_text(t)
print("transform17 ok")
