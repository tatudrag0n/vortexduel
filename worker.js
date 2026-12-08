// VORTEX DUEL: OVERBLADE — online room relay (Cloudflare Durable Objects)
// One DuelRoom per room code. The room is a dumb relay: it forwards inputs,
// state snapshots, FX events and signals between the two players, and answers
// pings itself so latency can be shown. Game logic lives entirely on the host.

function json(obj, status) {
  return new Response(JSON.stringify(obj), {
    status: status || 200,
    headers: { "content-type": "application/json; charset=utf-8" },
  });
}

export class DuelRoom {
  constructor(state, env) {
    this.state = state;
    this.env = env;
  }

  peers() {
    return this.state.getWebSockets();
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

    // Role / capacity checks happen after accept so the client gets a real
    // protocol message instead of a bare handshake failure.
    const roleTaken = this.state.getWebSockets(role).length > 0;
    const full = this.peers().length >= 2;
    this.state.acceptWebSocket(server, [role]);

    if (roleTaken) {
      try { server.send(JSON.stringify({ type: "role_taken" })); } catch (e) {}
      try { server.close(4002, "role taken"); } catch (e) {}
      return new Response(null, { status: 101, webSocket: client });
    }
    if (full) {
      try { server.send(JSON.stringify({ type: "room_full" })); } catch (e) {}
      try { server.close(4001, "room full"); } catch (e) {}
      return new Response(null, { status: 101, webSocket: client });
    }

    // Let everyone (including the newcomer) know the current headcount.
    this.broadcastAll({ type: "presence", count: this.peers().length });
    return new Response(null, { status: 101, webSocket: client });
  }

  async webSocketMessage(ws, message) {
    let m = null;
    try { m = JSON.parse(message); } catch (e) {}
    if (m && m.type === "ping") {
      try { ws.send(JSON.stringify({ type: "pong", t: m.t })); } catch (e) {}
      return;
    }
    // Everything else is relayed verbatim to the other player.
    this.broadcast(ws, typeof message === "string" ? message : new TextDecoder().decode(message));
  }

  async webSocketClose(ws) {
    this.broadcast(ws, { type: "peer_left" });
  }

  async webSocketError(ws) {
    this.broadcast(ws, { type: "peer_left" });
  }
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === "/health") return json({ ok: true, game: "vortexduel" });
    if (url.pathname === "/ws") {
      const room = (url.searchParams.get("room") || "").toUpperCase();
      if (!/^[A-Z0-9]{4,8}$/.test(room)) return json({ error: "bad room code" }, 400);
      const stub = env.DUEL_ROOMS.get(env.DUEL_ROOMS.idFromName(room));
      return stub.fetch(request);
    }
    return env.ASSETS.fetch(request);
  },
};
