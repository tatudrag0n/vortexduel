// VORTEX DUEL: OVERBLADE — online room relay (Cloudflare Durable Objects)
// One DuelRoom per room code, up to 6 players. The room is a dumb relay: it
// assigns player slots (host = P1, guests = P2..P6), forwards inputs, state
// snapshots, FX events and signals between everyone, and answers pings itself
// so latency can be shown. Game logic lives entirely on the host.

const MAX_PLAYERS = 6;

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

  // Sockets that are actually open (closing ones may still be listed).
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

    // Role / capacity checks happen after accept so the client gets a real
    // protocol message instead of a bare handshake failure.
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
    // Everything else is relayed verbatim to the other players.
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
    return env.ASSETS.fetch(request);
  },
};
