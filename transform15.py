#!/usr/bin/env python3
"""Round 15: stats 0-10 scale (pool 25, base 5) + slimmer title page.
- Hamburger menu top-right: 操作方法 + 設定 (sound/pixel/touch moved there).
- Controls box and long descriptions removed from the title card.
"""
import pathlib

root = pathlib.Path(__file__).parent
path = root / "public" / "index.html"
text = path.read_text()

def patch(old, new):
    global text
    assert text.count(old) == 1, f"count={text.count(old)} for {old[:80]!r}"
    text = text.replace(old, new)

# ------------------------------------------------------------ stats 0-10
patch("""    // Stat allocation: 10 points over 5 stats (0-5 each, base 2 = neutral).
    const STAT_DEFS = [
      { key: 'atk', label: '攻撃', desc: '斬撃ダメージ', fmt: (v) => '×' + (1 + (v - 2) * 0.09).toFixed(2) },
      { key: 'spd', label: '速度', desc: '移動速度', fmt: (v) => '×' + (1 + (v - 2) * 0.07).toFixed(2) },
      { key: 'vit', label: '体力', desc: '最大HP', fmt: (v) => String(Math.round(100 * (1 + (v - 2) * 0.12))) },
      { key: 'pry', label: 'パリィ', desc: '受付時間', fmt: (v) => '×' + (1 + (v - 2) * 0.18).toFixed(2) },
      { key: 'dsh', label: 'ダッシュ', desc: '回復速度', fmt: (v) => '×' + (1 / (1 - (v - 2) * 0.12)).toFixed(2) }
    ];
    const STAT_POOL = 10;
    const DEFAULT_STATS = { atk: 2, spd: 2, vit: 2, pry: 2, dsh: 2 };""",
"""    // Stat allocation: 25 points over 5 stats (0-10 each, base 5 = neutral).
    const STAT_DEFS = [
      { key: 'atk', label: '攻撃', desc: '斬撃ダメージ', fmt: (v) => '×' + (1 + (v - 5) * 0.054).toFixed(2) },
      { key: 'spd', label: '速度', desc: '移動速度', fmt: (v) => '×' + (1 + (v - 5) * 0.042).toFixed(2) },
      { key: 'vit', label: '体力', desc: '最大HP', fmt: (v) => String(Math.round(100 * (1 + (v - 5) * 0.072))) },
      { key: 'pry', label: 'パリィ', desc: '受付時間', fmt: (v) => '×' + (1 + (v - 5) * 0.108).toFixed(2) },
      { key: 'dsh', label: 'ダッシュ', desc: '回復速度', fmt: (v) => '×' + (1 / (1 - (v - 5) * 0.072)).toFixed(2) }
    ];
    const STAT_POOL = 25;
    const STAT_MAX = 10;
    const DEFAULT_STATS = { atk: 5, spd: 5, vit: 5, pry: 5, dsh: 5 };""")

patch("""        if (!Number.isFinite(v) || v < 0 || v > 5) return { ...DEFAULT_STATS };""",
"""        if (!Number.isFinite(v) || v < 0 || v > STAT_MAX) return { ...DEFAULT_STATS };""")

patch("""      return {
        atk: 1 + (st.atk - 2) * 0.09,
        spd: 1 + (st.spd - 2) * 0.07,
        vit: 1 + (st.vit - 2) * 0.12,
        pry: 1 + (st.pry - 2) * 0.18,
        dsh: 1 - (st.dsh - 2) * 0.12 // multiplies dash cooldown (lower = faster)
      };""",
"""      return {
        atk: 1 + (st.atk - 5) * 0.054,
        spd: 1 + (st.spd - 5) * 0.042,
        vit: 1 + (st.vit - 5) * 0.072,
        pry: 1 + (st.pry - 5) * 0.108,
        dsh: 1 - (st.dsh - 5) * 0.072 // multiplies dash cooldown (lower = faster)
      };""")

patch("""      let myStats = sanitizeStats(JSON.parse(localStorage.getItem('vd_stats') || 'null'));""",
"""      let myStats = (() => {
        const saved = JSON.parse(localStorage.getItem('vd_stats2') || 'null');
        if (saved) return sanitizeStats(saved);
        // Migrate the old 0-5 scale build by doubling it.
        const old = JSON.parse(localStorage.getItem('vd_stats') || 'null');
        if (old) {
          const doubled = {};
          for (const d of STAT_DEFS) doubled[d.key] = (Number(old[d.key]) || 0) * 2;
          return sanitizeStats(doubled);
        }
        return { ...DEFAULT_STATS };
      })();""")

patch("""    const STAT_PRESETS = {
        balance: { atk: 2, spd: 2, vit: 2, pry: 2, dsh: 2 },
        attack: { atk: 5, spd: 2, vit: 1, pry: 0, dsh: 2 },
        speed: { atk: 1, spd: 5, vit: 1, pry: 1, dsh: 2 },
        guard: { atk: 1, spd: 1, vit: 4, pry: 4, dsh: 0 },
        parry: { atk: 2, spd: 1, vit: 1, pry: 5, dsh: 1 }
      };""",
"""    const STAT_PRESETS = {
        balance: { atk: 5, spd: 5, vit: 5, pry: 5, dsh: 5 },
        attack: { atk: 10, spd: 5, vit: 2, pry: 1, dsh: 7 },
        speed: { atk: 2, spd: 10, vit: 2, pry: 3, dsh: 8 },
        guard: { atk: 2, spd: 2, vit: 9, pry: 9, dsh: 3 },
        parry: { atk: 4, spd: 3, vit: 2, pry: 10, dsh: 6 }
      };""")

# stat panel: bar instead of pips, compact
patch("""        rows.innerHTML = STAT_DEFS.map((d) => {
          const v = myStats[d.key];
          const pips = '●'.repeat(v) + '<span class="off">' + '●'.repeat(5 - v) + '</span>';
          return `<div class="stat-row">
            <div class="stat-name">${d.label}<small>${d.desc}</small></div>
            <button class="stat-btn" data-stat="${d.key}" data-dir="-1" ${v <= 0 ? 'disabled' : ''}>−</button>
            <div class="stat-pips">${pips}</div>
            <button class="stat-btn" data-stat="${d.key}" data-dir="1" ${v >= 5 || used >= STAT_POOL ? 'disabled' : ''}>＋</button>
            <div class="stat-val">${d.fmt(v)}</div>
          </div>`;
        }).join('');""",
"""        rows.innerHTML = STAT_DEFS.map((d) => {
          const v = myStats[d.key];
          const segs = Array.from({ length: 10 }, (_, i) =>
            `<span class="stat-seg${i < v ? ' on' : ''}"></span>`).join('');
          return `<div class="stat-row">
            <div class="stat-name">${d.label}<small>${d.desc}</small></div>
            <button class="stat-btn" data-stat="${d.key}" data-dir="-1" ${v <= 0 ? 'disabled' : ''}>−</button>
            <div class="stat-bar">${segs}</div>
            <button class="stat-btn" data-stat="${d.key}" data-dir="1" ${v >= STAT_MAX || used >= STAT_POOL ? 'disabled' : ''}>＋</button>
            <div class="stat-val">${v} <small>${d.fmt(v)}</small></div>
          </div>`;
        }).join('');""")

patch("""            if (next[key] < 0 || next[key] > 5) return;""",
"""            if (next[key] < 0 || next[key] > STAT_MAX) return;""")

assert text.count("localStorage.setItem('vd_stats', JSON.stringify(myStats));") == 2
text = text.replace("localStorage.setItem('vd_stats', JSON.stringify(myStats));",
                    "localStorage.setItem('vd_stats2', JSON.stringify(myStats));")

patch("""    .stat-row { display: grid; grid-template-columns: 86px 34px 1fr 34px 44px; align-items: center; gap: 8px; margin: 6px 0; font-family: 'Noto Sans JP', sans-serif; }""",
"""    .stat-row { display: grid; grid-template-columns: 86px 30px 1fr 30px 62px; align-items: center; gap: 8px; margin: 4px 0; font-family: 'Noto Sans JP', sans-serif; }""")
patch("""    .stat-btn { height: 34px; font-size: 18px;""",
"""    .stat-btn { height: 30px; font-size: 16px;""")
patch("""    .stat-pips { font-size: 17px; letter-spacing: 4px; text-align: center; color: var(--gold); }
    .stat-pips .off { color: rgba(255,255,255,.22); }""",
"""    .stat-bar { display: flex; gap: 3px; }
    .stat-seg { flex: 1; height: 14px; background: rgba(255,255,255,.14); }
    .stat-seg.on { background: var(--gold); }""")

# ------------------------------------------------------------ hamburger menu
patch("""    <div class="top-bar">
      <button id="btn-home" class="util-btn" style="display:none;">⌂ TITLE</button>
      <button id="btn-net" class="util-btn"><span class="status-dot" id="net-dot"></span><span id="net-label">ONLINE</span></button>
      <button id="btn-pixel" class="util-btn">🕹 PIXEL ON</button>
      <button id="btn-touch" class="util-btn">🎮 TOUCH</button>
      <button id="btn-sound" class="util-btn">🔊 SFX ON</button>
    </div>""",
"""    <div class="top-bar">
      <button id="btn-home" class="util-btn" style="display:none;">⌂ TITLE</button>
      <button id="btn-net" class="util-btn"><span class="status-dot" id="net-dot"></span><span id="net-label">ONLINE</span></button>
      <button id="btn-menu" class="util-btn" aria-label="メニュー">☰</button>
    </div>

    <!-- Hamburger drawer: controls + settings -->
    <div id="menu-backdrop" class="menu-backdrop hidden"></div>
    <aside id="menu-drawer" class="menu-drawer hidden">
      <div class="menu-head">
        <span>メニュー</span>
        <button id="btn-menu-close" class="util-btn">✕</button>
      </div>
      <h3>操作方法</h3>
      <div class="menu-controls">
        <div>
          <h4 class="p1-c">P1</h4>
          <div>移動: <span class="kbd">W</span><span class="kbd">A</span><span class="kbd">S</span><span class="kbd">D</span>（斜め上で移動＋ジャンプ）</div>
          <div>斬撃: <span class="kbd">J</span>/<span class="kbd">Z</span> 長押しで溜め</div>
          <div>パリィ: <span class="kbd">K</span>/<span class="kbd">X</span>　ダッシュ: <span class="kbd">L</span>/<span class="kbd">C</span>　奥義: <span class="kbd">U</span>/<span class="kbd">V</span></div>
        </div>
        <div>
          <h4 class="p2-c">P2（2人対戦）</h4>
          <div>移動: <span class="kbd">↑</span><span class="kbd">←</span><span class="kbd">↓</span><span class="kbd">→</span></div>
          <div>斬撃: <span class="kbd">M</span>　パリィ: <span class="kbd">,</span>　ダッシュ: <span class="kbd">.</span>　奥義: <span class="kbd">/</span></div>
        </div>
        <div>
          <h4>スマホ</h4>
          <div>左半分タッチでスティック出現。斜め上で移動＋ジャンプ、はじきでダッシュ。右側ボタンで斬撃／パリィ／奥義。</div>
        </div>
        <div>斬撃 ＞ パリィ ＞ 読合。3ラウンド先取、乱戦は最後の1人が勝ち。</div>
      </div>
      <h3>設定</h3>
      <div class="menu-settings">
        <button id="btn-sound" class="util-btn">🔊 SFX ON</button>
        <button id="btn-pixel" class="util-btn">🕹 PIXEL ON</button>
        <button id="btn-touch" class="util-btn">🎮 TOUCH</button>
      </div>
    </aside>""")

patch("""    #go-rating { font-size: 15px; font-weight: 900; color: var(--gold); min-height: 20px; margin-top: 2px; }""",
"""    #go-rating { font-size: 15px; font-weight: 900; color: var(--gold); min-height: 20px; margin-top: 2px; }
    .menu-backdrop { position: absolute; inset: 0; background: rgba(4,8,20,.55); z-index: 60; }
    .menu-drawer { position: absolute; top: 0; right: 0; height: 100%; width: min(340px, 88vw); z-index: 61; background: var(--panel-bg); border-left: 2px solid rgba(255,255,255,.2); padding: calc(14px + env(safe-area-inset-top)) 18px 18px; overflow-y: auto; font-family: 'Noto Sans JP', sans-serif; text-align: left; }
    .menu-drawer.hidden, .menu-backdrop.hidden { display: none; }
    .menu-head { display: flex; justify-content: space-between; align-items: center; font-weight: 900; font-size: 16px; margin-bottom: 8px; }
    .menu-drawer h3 { font-size: 13px; letter-spacing: .15em; color: var(--gold); margin: 16px 0 8px; }
    .menu-controls { font-size: 12.5px; line-height: 1.9; color: var(--muted); }
    .menu-controls h4 { font-size: 12px; margin: 10px 0 2px; }
    .menu-settings { display: flex; flex-direction: column; gap: 8px; align-items: stretch; }
    .menu-settings .util-btn { text-align: left; }""")

# menu wiring (next to sound button binding)
patch("""      bindInstant(document.getElementById('btn-sound'), () => {""",
"""      const menuDrawer = document.getElementById('menu-drawer');
      const menuBackdrop = document.getElementById('menu-backdrop');
      const setMenu = (open) => {
        menuDrawer.classList.toggle('hidden', !open);
        menuBackdrop.classList.toggle('hidden', !open);
      };
      bindInstant(document.getElementById('btn-menu'), () => setMenu(menuDrawer.classList.contains('hidden')));
      bindInstant(document.getElementById('btn-menu-close'), () => setMenu(false));
      menuBackdrop.addEventListener('click', () => setMenu(false));

      bindInstant(document.getElementById('btn-sound'), () => {""")

# ------------------------------------------------------------ trim title card
patch("""              <h2 class="p1-c">VS CPU [TACTICAL AI]</h2>
              <p>軌道予測・溜め斬撃・ジャストパリィを駆使する戦術AIとの1対1真剣勝負</p>""",
"""              <h2 class="p1-c">VS CPU</h2>
              <p>戦術AIと1対1</p>""")

patch("""              <h2 class="p2-c">2P LOCAL [VERSUS]</h2>
              <p>1台のキーボードで白熱の対人読み合いバトル（3ラウンド先取制）</p>
            </div>
            <div style="font-size:11px; color:var(--gold); font-weight:700; padding:6px 0;">
              斬撃(SLASH) ＞ パリィ(PARRY) ＞ 読合(YOMI)
            </div>""",
"""              <h2 class="p2-c">2P LOCAL</h2>
              <p>1台のキーボードで対人戦</p>
            </div>""")

patch("""          <h2>⚔ ステ振り / STATS</h2>
          <p>10ポイントを5つのステータスに振り分け（各0〜5、初期値2）。オンラインでも自分の振りのまま戦えます。</p>""",
"""          <h2>⚔ ステ振り</h2>
          <p>25ポイントを振り分け（各0〜10）</p>""")

patch("""          <h2>🌐 ONLINE VERSUS [ROOM MATCH]</h2>
          <p>ランダムマッチはレートが近い相手と最大4人で対戦（不足分はCPU補充、結果でレートが変動）。ルームコード対戦は最大6人まで参加できるフレンド戦です。</p>""",
"""          <h2>🌐 ONLINE</h2>
          <p>ランダムマッチ＝レート戦（最大4人）／ルームコード＝最大6人のフレンド戦</p>""")

# remove controls box + quick hint from title card
import re
pattern = re.compile(r"""        <div class="controls-box">.*?\n        <div class="quick-hint">.*?</div>\n""", re.S)
assert len(pattern.findall(text)) == 1
text = pattern.sub("", text)

path.write_text(text)
print("transform15 ok")
