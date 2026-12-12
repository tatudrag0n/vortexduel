#!/usr/bin/env python3
"""Round 18: public room list.
- Create-room has a 公開ルーム toggle (default ON). Only public rooms are
  registered in the Matchmaker DO registry and shown in the list.
- Host heartbeats every 10s with participant count; entries expire after
  30s without heartbeat; unregistered on match start / teardown.
- Online panel shows the list with join buttons, auto-refresh 10s.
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

patch("""    if (request.headers.get("Upgrade") !== "websocket") {
      return new Response("expected websocket", { status: 426 });
    }
    const pid = url.searchParams.get("pid");""",
"""    // Public room registry (only rooms whose host chose 公開 are listed).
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

    if (request.headers.get("Upgrade") !== "websocket") {
      return new Response("expected websocket", { status: 426 });
    }
    const pid = url.searchParams.get("pid");""")

patch("""    if (url.pathname === "/api/rematch") {""",
"""    if (url.pathname === "/api/rooms" || url.pathname === "/api/rooms/register" ||
        url.pathname === "/api/rooms/unregister") {
      const stub = env.MATCHMAKER.get(env.MATCHMAKER.idFromName("global"));
      const inner = new URL(request.url);
      inner.pathname = url.pathname.replace("/api", "");
      return stub.fetch(new Request(inner.toString(), request));
    }
    if (url.pathname === "/api/rematch") {""")
p.write_text(t)
print("worker ok")

# ---------------------------------------------------------------- index.html
p = root / "public" / "index.html"
t = p.read_text()

patch("""            <div class="net-row">
              <button id="btn-create-room" class="start-btn btn-violet">CREATE ROOM / ルームを作る</button>
            </div>""",
"""            <div class="net-row">
              <button id="btn-create-room" class="start-btn btn-violet">CREATE ROOM / ルームを作る</button>
              <label style="display:flex; align-items:center; gap:6px; font-size:13px; font-weight:700; cursor:pointer; white-space:nowrap;">
                <input type="checkbox" id="chk-public-room" checked style="width:18px; height:18px;" /> 公開ルーム（一覧に表示）
              </label>
            </div>
            <div id="public-rooms" style="margin-top:12px; text-align:left;">
              <div style="display:flex; justify-content:space-between; align-items:center;">
                <span style="font-size:13px; font-weight:900; letter-spacing:.08em;">公開ルーム一覧</span>
                <button id="btn-refresh-rooms" class="preset-btn">↻ 更新</button>
              </div>
              <div id="public-room-list" style="font-size:13px; color:var(--muted); margin-top:6px;">読み込み中…</div>
            </div>""")

# client state + registry helpers
patch("""      let slotStats = {}; // host: slot -> sanitized stats from hello""",
"""      let slotStats = {}; // host: slot -> sanitized stats from hello
      let publicRoomTimer = null; // heartbeat while hosting a public room""")

patch("""      function teardownNet(silent) {""",
"""      function stopPublicRoom() {
        if (publicRoomTimer) {
          clearInterval(publicRoomTimer);
          publicRoomTimer = null;
          if (netRoom) {
            fetch('/api/rooms/unregister', {
              method: 'POST', headers: { 'content-type': 'application/json' },
              body: JSON.stringify({ room: netRoom }), keepalive: true
            }).catch(() => {});
          }
        }
      }
      function startPublicRoom(room) {
        stopPublicRoom();
        const beat = () => {
          fetch('/api/rooms/register', {
            method: 'POST', headers: { 'content-type': 'application/json' },
            body: JSON.stringify({ room, hostName: myName || 'RONIN', count: Math.max(1, presenceSlots.length) })
          }).catch(() => {});
        };
        beat();
        publicRoomTimer = setInterval(beat, 10000);
      }
      function refreshPublicRooms() {
        const list = document.getElementById('public-room-list');
        if (!list) return;
        fetch('/api/rooms').then((r) => r.json()).then((d) => {
          const rooms = (d && d.rooms) || [];
          if (!rooms.length) {
            list.textContent = '公開ルームはありません。作って待とう。';
            return;
          }
          list.innerHTML = rooms.map((r) =>
            `<div style="display:flex; justify-content:space-between; align-items:center; gap:8px; padding:6px 0; border-bottom:1px solid rgba(255,255,255,.12);">
               <span><b style="color:#fff;">${r.hostName}</b> のルーム <span style="letter-spacing:.1em;">${r.room}</span>（${r.count}/6人）</span>
               <button class="preset-btn" data-join-room="${r.room}">参加</button>
             </div>`).join('');
          list.querySelectorAll('[data-join-room]').forEach((btn) => {
            btn.addEventListener('click', () => {
              sound.unlock();
              connectNet(btn.dataset.joinRoom, 'guest');
            });
          });
        }).catch(() => { list.textContent = '一覧を取得できませんでした'; });
      }

      function teardownNet(silent) {
        stopPublicRoom();""")

# create room: register if public
patch("""      bindInstant(document.getElementById('btn-create-room'), () => {
        sound.unlock();
        const chars = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789';
        let code = '';
        for (let i = 0; i < 6; i++) code += chars[Math.floor(Math.random() * chars.length)];
        connectNet(code, 'host');
      });""",
"""      bindInstant(document.getElementById('btn-create-room'), () => {
        sound.unlock();
        const chars = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789';
        let code = '';
        for (let i = 0; i < 6; i++) code += chars[Math.floor(Math.random() * chars.length)];
        connectNet(code, 'host');
        if (document.getElementById('chk-public-room').checked) startPublicRoom(code);
      });
      document.getElementById('btn-refresh-rooms').addEventListener('click', refreshPublicRooms);
      refreshPublicRooms();
      setInterval(() => {
        if (!document.getElementById('overlay-title').classList.contains('hidden') && !netRole) {
          refreshPublicRooms();
        }
      }, 10000);""")

# unregister when the match starts (joining mid-match is not supported)
patch("""      function startHostMatch() {
        if (netRole !== 'host' || !netClient) return;""",
"""      function startHostMatch() {
        if (netRole !== 'host' || !netClient) return;
        stopPublicRoom();""")

p.write_text(t)
print("index ok")
