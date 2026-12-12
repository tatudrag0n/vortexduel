#!/usr/bin/env python3
"""Round 15b: collapsible stat panel + compact title card."""
import pathlib

p = pathlib.Path(__file__).parent / "public" / "index.html"
t = p.read_text()

def patch(old, new):
    global t
    assert t.count(old) == 1, (t.count(old), old[:70])
    t = t.replace(old, new)

patch("""          <h2>⚔ ステ振り</h2>
          <p>25ポイントを振り分け（各0〜10）</p>
          <div id="stat-rows"></div>""",
"""          <h2 id="stat-toggle" style="cursor:pointer;">⚔ ステ振り <span id="stat-summary" style="font-size:12px; color:var(--muted); font-weight:700;"></span> <span id="stat-caret">▸</span></h2>
          <div id="stat-body" style="display:none;">
          <p>25ポイントを振り分け（各0〜10）</p>
          <div id="stat-rows"></div>""")

patch("""            <button class="preset-btn" data-preset="parry">パリィ職人</button>
          </div>
        </div>""",
"""            <button class="preset-btn" data-preset="parry">パリィ職人</button>
          </div>
          </div>
        </div>""")

patch("""        document.getElementById('stat-remaining').textContent =""",
"""        const summary = document.getElementById('stat-summary');
        if (summary) summary.textContent = STAT_DEFS.map((d) => `${d.label}${myStats[d.key]}`).join(' ');
        document.getElementById('stat-remaining').textContent =""")

patch("""      });
      renderStatPanel();
      document.addEventListener('pointerdown'""",
"""      });
      renderStatPanel();
      document.getElementById('stat-toggle').addEventListener('click', () => {
        const body = document.getElementById('stat-body');
        const open = body.style.display === 'none';
        body.style.display = open ? '' : 'none';
        document.getElementById('stat-caret').textContent = open ? '▾' : '▸';
      });
      document.addEventListener('pointerdown'""")

patch("""    .menu-settings .util-btn { text-align: left; }""",
"""    .menu-settings .util-btn { text-align: left; }
    /* Compact title card */
    .card { padding: 18px 22px; }
    .mode-grid { gap: 12px; margin-bottom: 12px; }
    .mode-panel { padding: 12px 14px; }
    .online-panel { padding: 12px 14px; margin-bottom: 12px; }
    .start-btn { padding: 11px 14px; }
    .net-row { margin-top: 8px; }
    @media (max-width: 560px) {
      .card { padding: 14px 12px; }
      .title { font-size: clamp(44px, 14vw, 64px) !important; }
      .subtitle { font-size: 12px; }
      .mode-panel p { display: none; }
      .stat-name small { display: none; }
    }""")

p.write_text(t)
print("transform15b ok")
