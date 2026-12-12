// Ponte do Pocket Client na Cloudflare.
//
//   PC (bridge/relay.py) ──wss /ws/bridge──┐
//                                          ├── Room (um Durable Object por PC)
//   celular (web/app.js) ──wss /ws/phone───┘
//
//   POST /api/pair {code} ── Directory (um só) troca o código de 6 caracteres pelo id do PC,
//                            e o Room do PC cria uma chave longa para aquele celular.
//
// O Room só repassa os tipos de mensagem do protocolo (seção 6 do plano). Do celular para o PC
// passam só "accept", "decline" e "getValorantStore": nada de chamadas arbitrárias.

import { DurableObject } from "cloudflare:workers";

const CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"; // sem 0/O, 1/I/L
const CODE_RE = /^[ABCDEFGHJKMNPQRSTUVWXYZ23456789]{6}$/;
const CODE_TTL_MS = 10 * 60 * 1000;
const PC_RE = /^[a-f0-9]{32}$/;
const RATE_WINDOW_MS = 10 * 60 * 1000;
const RATE_MAX_FAILURES = 10;
const MAX_DEVICES = 20;
const PHONE_COMMANDS = new Set(["accept", "decline"]);
// Último valor de cada tipo, para o celular abrir já com o estado atual.
const CACHED = ["status", "phase", "champions", "gameIcons", "valorantStore", "lolShop", "queue", "readyCheck", "champSelect"];
const CLEARED_BY_PHASE = { queue: "Matchmaking", readyCheck: "ReadyCheck", champSelect: "ChampSelect" };

const json = (data, status = 200) =>
  new Response(JSON.stringify(data), {
    status,
    headers: { "content-type": "application/json", "cache-control": "no-store" },
  });

async function sha256(text) {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

function randomToken(bytes = 32) {
  const raw = crypto.getRandomValues(new Uint8Array(bytes));
  return btoa(String.fromCharCode(...raw)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function randomCode() {
  // Amostragem por rejeição: sem viés para nenhuma letra.
  const limit = 256 - (256 % CODE_ALPHABET.length);
  let code = "";
  while (code.length < 6) {
    for (const b of crypto.getRandomValues(new Uint8Array(12))) {
      if (b < limit && code.length < 6) code += CODE_ALPHABET[b % CODE_ALPHABET.length];
    }
  }
  return code;
}

const directory = (env) => env.DIRECTORY.get(env.DIRECTORY.idFromName("directory"));
const room = (env, pcId) => env.ROOM.get(env.ROOM.idFromName(pcId));

// --------------------------------------------------------------------------- Worker

export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    if (url.pathname === "/api/pair") {
      if (request.method !== "POST") return json({ error: "method" }, 405);
      return pair(request, env);
    }

    if (url.pathname === "/ws/bridge" || url.pathname === "/ws/phone") {
      if (request.headers.get("Upgrade") !== "websocket") return new Response("Esperado WebSocket", { status: 426 });
      const pcId = url.searchParams.get("pc") || "";
      if (!PC_RE.test(pcId)) return new Response("pc inválido", { status: 400 });
      return room(env, pcId).fetch(request);
    }

    if (url.pathname === "/download" || url.pathname.startsWith("/download/")) return download(url, env);

    return new Response("Não encontrado", { status: 404 });
  },
};

// O programa do PC: /download baixa direto, com o nome certo.
async function download(url, env) {
  const asset = await env.ASSETS.fetch(new URL("/download/PocketClient.exe", url));
  if (!asset.ok) return new Response("Download indisponível no momento", { status: 404 });
  const headers = new Headers(asset.headers);
  headers.set("content-type", "application/vnd.microsoft.portable-executable");
  headers.set("content-disposition", 'attachment; filename="PocketClient.exe"');
  return new Response(asset.body, { status: 200, headers });
}

async function pair(request, env) {
  let body;
  try {
    body = await request.json();
  } catch {
    return json({ error: "invalid" }, 400);
  }
  const code = String(body?.code ?? "").toUpperCase().replace(/[^A-Z0-9]/g, "");
  const ip = request.headers.get("CF-Connecting-IP") || "local";
  // Código em formato errado também conta como tentativa errada.
  const result = await directory(env).redeem(CODE_RE.test(code) ? code : "", ip);
  if (result.error) return json({ error: result.error }, result.error === "rate" ? 429 : 404);
  const token = await room(env, result.pcId).createDevice();
  return json({ pcId: result.pcId, token });
}

// --------------------------------------------------------------------------- Directory

export class Directory extends DurableObject {
  async createCode(pcId) {
    const s = this.ctx.storage;
    const old = await s.get(`pc:${pcId}`);
    if (old) await s.delete(`code:${old}`);
    let code;
    do code = randomCode();
    while (await s.get(`code:${code}`));
    const expiresAt = Date.now() + CODE_TTL_MS;
    await s.put({ [`code:${code}`]: { pcId, expiresAt }, [`pc:${pcId}`]: code });
    if (!(await s.getAlarm())) await s.setAlarm(Date.now() + 60 * 60 * 1000);
    return { code, expiresAt };
  }

  async redeem(code, ip) {
    const s = this.ctx.storage;
    const now = Date.now();
    const rateKey = `rl:${ip}`;
    const rate = (await s.get(rateKey)) || { failures: 0, since: now };
    if (now - rate.since > RATE_WINDOW_MS) Object.assign(rate, { failures: 0, since: now });
    if (rate.failures >= RATE_MAX_FAILURES) return { error: "rate" };

    const entry = code ? await s.get(`code:${code}`) : null;
    if (!entry || entry.expiresAt < now) {
      rate.failures += 1;
      await s.put(rateKey, rate);
      if (entry) await s.delete(`code:${code}`);
      return { error: "invalid" };
    }
    await s.delete([`code:${code}`, `pc:${entry.pcId}`]); // vale uma vez só
    return { pcId: entry.pcId };
  }

  // Limpeza de hora em hora: códigos vencidos e contadores de tentativas antigos.
  async alarm() {
    const s = this.ctx.storage;
    const now = Date.now();
    const stale = [];
    for (const [key, value] of await s.list({ prefix: "code:" })) {
      if (value.expiresAt < now) stale.push(key, `pc:${value.pcId}`);
    }
    for (const [key, value] of await s.list({ prefix: "rl:" })) {
      if (now - value.since > RATE_WINDOW_MS) stale.push(key);
    }
    for (let i = 0; i < stale.length; i += 128) await s.delete(stale.slice(i, i + 128));
    if ((await s.list({ limit: 1 })).size) await s.setAlarm(now + 60 * 60 * 1000);
  }
}

// --------------------------------------------------------------------------- Room

export class Room extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    // Responde o "ping" de manutenção sem acordar o objeto (hibernação = custo zero parado).
    ctx.setWebSocketAutoResponse(new WebSocketRequestResponsePair("ping", "pong"));
  }

  async fetch(request) {
    const url = new URL(request.url);
    const [client, server] = Object.values(new WebSocketPair());
    const upgraded = new Response(null, { status: 101, webSocket: client });

    if (url.pathname === "/ws/bridge") {
      const secret = url.searchParams.get("secret") || "";
      if (secret.length < 20) return new Response("segredo inválido", { status: 401 });
      const hash = await sha256(secret);
      const known = await this.ctx.storage.get("secretHash");
      if (known && known !== hash) return new Response("segredo inválido", { status: 401 });
      if (!known) await this.ctx.storage.put({ secretHash: hash, pcId: url.searchParams.get("pc") });

      for (const old of this.ctx.getWebSockets("bridge")) {
        try { old.close(4000, "outra ponte conectou"); } catch { /* já fechado */ }
      }
      this.ctx.acceptWebSocket(server, ["bridge"]);
      server.send(JSON.stringify({ type: "clients", count: this.phones().length }));
      this.toPhones({ type: "bridge", online: true });
      return upgraded;
    }

    // celular
    const token = url.searchParams.get("token") || "";
    const devices = (await this.ctx.storage.get("devices")) || {};
    const key = token ? await sha256(token) : "";
    if (!devices[key]) {
      server.accept();
      server.close(4401, "pareamento inválido");
      return upgraded;
    }
    devices[key].lastSeen = Date.now();
    await this.ctx.storage.put("devices", devices);

    this.ctx.acceptWebSocket(server, ["phone"]);
    const cache = await this.ctx.storage.get(CACHED.map((t) => `cache:${t}`));
    for (const type of CACHED) {
      const raw = cache.get(`cache:${type}`);
      if (raw) server.send(raw);
    }
    server.send(JSON.stringify({ type: "bridge", online: this.bridges().length > 0 }));
    this.countToBridge();
    return upgraded;
  }

  // RPC chamado pelo Worker em /api/pair.
  async createDevice() {
    const devices = (await this.ctx.storage.get("devices")) || {};
    const token = randomToken();
    devices[await sha256(token)] = { created: Date.now(), lastSeen: 0 };
    const keys = Object.keys(devices).sort((a, b) => devices[a].created - devices[b].created);
    while (keys.length > MAX_DEVICES) delete devices[keys.shift()];
    await this.ctx.storage.put("devices", devices);
    this.toBridge({ type: "paired" }); // o código foi usado: a ponte pede outro
    return token;
  }

  async webSocketMessage(ws, raw) {
    if (typeof raw !== "string") return;
    let msg;
    try {
      msg = JSON.parse(raw);
    } catch {
      return;
    }
    const [tag] = this.ctx.getTags(ws);
    if (tag === "bridge") await this.fromBridge(msg, raw);
    else if (tag === "phone") await this.fromPhone(ws, msg);
  }

  async fromBridge(msg, raw) {
    if (msg.type === "newPairCode") {
      const pcId = await this.ctx.storage.get("pcId");
      const { code, expiresAt } = await this.env.DIRECTORY.get(this.env.DIRECTORY.idFromName("directory")).createCode(pcId);
      this.toBridge({ type: "pairCode", code, expiresAt });
      return;
    }
    if (msg.type === "revokeDevices") {
      await this.ctx.storage.delete("devices");
      for (const phone of this.phones()) {
        try { phone.close(4401, "desconectado pelo PC"); } catch { /* já fechado */ }
      }
      this.toBridge({ type: "clients", count: 0 });
      return;
    }
    if (!CACHED.includes(msg.type)) return;

    await this.ctx.storage.put(`cache:${msg.type}`, raw);
    if (msg.type === "phase") {
      const stale = Object.entries(CLEARED_BY_PHASE).filter(([, phase]) => phase !== msg.phase).map(([t]) => `cache:${t}`);
      await this.ctx.storage.delete(stale);
    }
    this.toPhones(raw);
  }

  async fromPhone(ws, msg) {
    if (msg.type === "getValorantStore") {
      const raw = await this.ctx.storage.get("cache:valorantStore");
      if (raw) ws.send(raw);
    } else if (PHONE_COMMANDS.has(msg.type)) {
      this.toBridge({ type: msg.type });
    }
  }

  async webSocketClose(ws, code, reason) {
    const [tag] = this.ctx.getTags(ws);
    try { ws.close(code === 1005 || code === 1006 ? 1000 : code, reason); } catch { /* já fechado */ }
    if (tag === "bridge" && this.bridges().every((b) => b === ws)) this.toPhones({ type: "bridge", online: false });
    if (tag === "phone") this.countToBridge(ws);
  }

  async webSocketError(ws) {
    await this.webSocketClose(ws, 1011, "erro");
  }

  // -- helpers ------------------------------------------------------------
  phones() { return this.ctx.getWebSockets("phone"); }
  bridges() { return this.ctx.getWebSockets("bridge"); }

  toPhones(data) {
    const raw = typeof data === "string" ? data : JSON.stringify(data);
    for (const phone of this.phones()) {
      try { phone.send(raw); } catch { /* fechando */ }
    }
  }

  toBridge(data) {
    const raw = JSON.stringify(data);
    for (const bridge of this.bridges()) {
      try { bridge.send(raw); } catch { /* fechando */ }
    }
  }

  countToBridge(closing = null) {
    this.toBridge({ type: "clients", count: this.phones().filter((p) => p !== closing).length });
  }
}
