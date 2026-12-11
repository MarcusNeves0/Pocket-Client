"use strict";
// Pocket Client: interface do celular. Vanilla JS, sem build step.

const CDRAGON_ICON = (id) =>
  `https://raw.communitydragon.org/latest/plugins/rcp-be-lol-game-data/global/default/v1/champion-icons/${id}.png`;

const POSITIONS = { top: "Topo", jungle: "Selva", middle: "Meio", bottom: "Atirador", utility: "Suporte" };
const CS_PHASES = { PLANNING: "Planejamento", BAN_PICK: "Bans e picks", FINALIZATION: "Finalização", GAME_STARTING: "Iniciando" };

// ---------------------------------------------------------------- armazenamento

const store = {
  get(k) { try { return localStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch { /* modo privado */ } },
};

const params = new URLSearchParams(location.search);
if (params.get("t")) store.set("token", params.get("t"));
const TOKEN = params.get("t") || store.get("token") || "";

// ---------------------------------------------------------------- estado

const S = {
  connected: false,
  status: { lol: false, valorant: false, summoner: null },
  phase: "None",
  queue: null,        // + receivedAt
  readyCheck: null,   // + receivedAt
  champSelect: null,  // + receivedAt
  champions: {},
  valorantStore: null, // + receivedAt
};

// ---------------------------------------------------------------- WebSocket

let ws = null;
let retry = 0;

function connect() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  ws = new WebSocket(`${proto}://${location.host}/ws?t=${encodeURIComponent(TOKEN)}`);
  ws.onopen = () => { retry = 0; setConnected(true); };
  ws.onmessage = (e) => { try { onMessage(JSON.parse(e.data)); } catch (err) { console.error(err); } };
  ws.onclose = () => {
    setConnected(false);
    const delay = Math.min(10000, 500 * 2 ** retry++);
    setTimeout(connect, delay);
  };
  ws.onerror = () => ws.close();
}

function send(msg) {
  if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(msg));
}

function setConnected(on) {
  S.connected = on;
  const el = document.getElementById("conn");
  el.className = "conn " + (on ? "on" : "off");
  document.getElementById("offline").hidden = on;
}

function onMessage(m) {
  const now = Date.now();
  switch (m.type) {
    case "status": S.status = m; break;
    case "phase":
      S.phase = m.phase;
      if (m.phase !== "Matchmaking") S.queue = null;
      if (m.phase !== "ReadyCheck") S.readyCheck = null;
      if (m.phase !== "ChampSelect") S.champSelect = null;
      break;
    case "queue": S.queue = { ...m, receivedAt: now }; break;
    case "readyCheck": S.readyCheck = { ...m, receivedAt: now }; break;
    case "champSelect": S.champSelect = { ...m, receivedAt: now }; break;
    case "champions": S.champions = m.names || {}; break;
    case "valorantStore": S.valorantStore = { ...m, receivedAt: now }; break;
    case "pong": return;
    default: return;
  }
  render();
}

// ---------------------------------------------------------------- rotas

const ROUTES = ["#/inicio", "#/lol", "#/valorant"];

function currentRoute() {
  return ROUTES.includes(location.hash) ? location.hash : null;
}

window.addEventListener("hashchange", () => {
  const r = currentRoute();
  if (r === "#/lol" || r === "#/valorant") store.set("lastGame", r);
  render();
});

document.getElementById("back").onclick = () => { location.hash = "#/inicio"; };

// ---------------------------------------------------------------- helpers

const $view = document.getElementById("view");
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const pad = (n) => String(n).padStart(2, "0");
const mmss = (s) => `${pad(Math.floor(s / 60))}:${pad(Math.floor(s % 60))}`;
const hhmmss = (s) => `${pad(Math.floor(s / 3600))}:${pad(Math.floor((s % 3600) / 60))}:${pad(Math.floor(s % 60))}`;
const elapsed = (obj) => (Date.now() - obj.receivedAt) / 1000;
const champName = (id) => S.champions[String(id)] || `#${id}`;

function champImg(id, cls = "") {
  if (!id) return `<span class="empty"></span>`;
  return `<img class="${cls}" src="${CDRAGON_ICON(id)}" alt="${esc(champName(id))}" loading="lazy">`;
}

// ---------------------------------------------------------------- render

function render() {
  const route = currentRoute() || "#/inicio";
  const titles = { "#/inicio": "Pocket Client", "#/lol": "League of Legends", "#/valorant": "VALORANT" };
  document.getElementById("title").textContent = titles[route];
  document.getElementById("back").hidden = route === "#/inicio";

  if (route === "#/lol") $view.innerHTML = renderLol();
  else if (route === "#/valorant") $view.innerHTML = renderValorant();
  else $view.innerHTML = renderHome();

  renderReadyCheck();
  tick();
}

function renderHome() {
  const lol = S.status.lol
    ? `<span class="pill ok">Cliente aberto</span>`
    : `<span class="pill">Cliente fechado</span>`;
  let val = `<span class="pill">Riot Client fechado</span>`;
  if (S.valorantStore) {
    val = S.valorantStore.source === "live"
      ? `<span class="pill ok">Loja disponível</span>`
      : `<span class="pill warn">Loja de hoje salva</span>`;
  }
  return `
    <div class="cards">
      <button class="card lol" onclick="location.hash='#/lol'">
        <h2>League of Legends</h2>${lol}
        ${S.status.summoner ? `<p class="muted">Conectado como ${esc(S.status.summoner)}</p>` : ""}
      </button>
      <button class="card val" onclick="location.hash='#/valorant'">
        <h2>VALORANT</h2>${val}
      </button>
    </div>`;
}

function renderLol() {
  if (!S.connected) return box("Conectando ao PC…", "Confira se a ponte está aberta no computador.");
  if (!S.status.lol) return box("Aguardando o LoL", "Abra o cliente do League of Legends no PC.");

  switch (S.phase) {
    case "Matchmaking": {
      const est = S.queue?.estimated ? `Estimado: ${mmss(S.queue.estimated)}` : "";
      return `<div class="state-box"><h2>Na fila</h2>
        <div class="big" data-tick="queue">00:00</div>
        <p class="muted">${est}</p></div>`;
    }
    case "ReadyCheck":
      return box("Partida encontrada", "Responda na tela de aceitar.");
    case "ChampSelect":
      return renderChampSelect();
    case "InProgress":
    case "Reconnect":
      return box("Partida em andamento", "Boa sorte! 🍀");
    case "WaitingForStats":
    case "PreEndOfGame":
    case "EndOfGame":
      return box("Fim de partida", "");
    default:
      return box("Tudo calmo", S.status.summoner ? `Conectado como ${esc(S.status.summoner)}` : "Conectado ao cliente.");
  }
}

function box(title, sub) {
  return `<div class="state-box"><h2>${title}</h2><p class="muted">${sub}</p></div>`;
}

function renderChampSelect() {
  const cs = S.champSelect;
  if (!cs) return box("Seleção de campeões", "Carregando…");

  const bans = (list) => {
    const items = [...list];
    while (items.length < 5) items.push(0);
    return items.map((id) => champImg(id)).join("");
  };

  const player = (p, mine) => {
    const isMe = mine && p.cellId === cs.localCellId;
    const shown = p.championId || (mine ? p.intentId : 0);
    const isIntent = !p.championId && mine && p.intentId;
    const label = p.championId ? champName(p.championId)
      : isIntent ? champName(p.intentId)
      : p.isActing ? "Escolhendo…" : "—";
    const pos = mine ? (POSITIONS[p.position] || "") : "";
    return `<div class="player ${p.isActing ? "acting" : ""} ${isMe ? "me" : ""}">
      ${champImg(shown, isIntent ? "intent" : "")}
      <div><div class="name">${esc(label)}${isMe ? " (você)" : ""}</div><div class="pos">${pos}</div></div>
    </div>`;
  };

  return `
    <div class="cs-header">
      <span class="cs-phase">${CS_PHASES[cs.phase] || esc(cs.phase)}</span>
      <span class="cs-timer" data-tick="cs">0</span>
    </div>
    <div class="bans">
      <div class="row">${bans(cs.bans.mine)}</div>
      <div class="row">${bans(cs.bans.theirs)}</div>
    </div>
    <div class="teams">
      <div class="team mine"><h3>Seu time</h3>${cs.myTeam.map((p) => player(p, true)).join("")}</div>
      <div class="team theirs"><h3>Inimigos</h3>${cs.theirTeam.map((p) => player(p, false)).join("")}</div>
    </div>`;
}

function renderValorant() {
  const st = S.valorantStore;
  if (!st) {
    return box("Riot Client fechado", "Abra o Riot Client no PC para ver a loja do dia. (A integração com a loja real chega na Fase 4.)");
  }
  if (st.error) return box("Não foi possível ler a loja", "A Riot mudou algo; aguarde uma atualização.");
  const saved = st.source === "cache" && st.savedAt
    ? `<span class="pill warn">Salva às ${esc(new Date(st.savedAt).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" }))}</span>`
    : "";
  const skins = st.skins.map((s) => `
    <div class="skin">
      <div class="img">${s.image ? `<img src="${esc(s.image)}" alt="">` : `<span class="ph">sem imagem</span>`}</div>
      <div class="name">${esc(s.name)}</div>
      <div class="price">${s.priceVP} VP</div>
    </div>`).join("");
  return `
    <div class="store-head">
      <div><div class="muted">Próxima loja em</div><div class="store-timer" data-tick="store">--:--:--</div></div>
      ${saved}
    </div>
    <div class="skins">${skins}</div>`;
}

// ---------------------------------------------------------------- ready check (overlay)

let lastReadyActive = false;

function renderReadyCheck() {
  const rc = S.readyCheck;
  const active = S.status.lol && S.phase === "ReadyCheck" && rc && rc.state === "InProgress";
  document.getElementById("ready").hidden = !active;

  if (active && !lastReadyActive && navigator.vibrate) navigator.vibrate([400, 200, 400, 200, 400]);
  lastReadyActive = !!active;
  if (!active) return;

  const answered = rc.response === "Accepted" || rc.response === "Declined";
  document.getElementById("ready-actions").hidden = answered;
  const status = document.getElementById("ready-status");
  status.hidden = !answered;
  status.textContent = rc.response === "Accepted" ? "Aceito ✓, aguardando os outros" : "Recusado";
}

document.getElementById("accept").onclick = () => send({ type: "accept" });
document.getElementById("decline").onclick = () => send({ type: "decline" });

// ---------------------------------------------------------------- contadores locais

function tick() {
  const set = (key, text) => {
    const el = document.querySelector(`[data-tick="${key}"]`);
    if (el) el.textContent = text;
  };
  if (S.queue) set("queue", mmss(S.queue.timeInQueue + elapsed(S.queue)));
  if (S.champSelect) set("cs", Math.max(0, Math.ceil(S.champSelect.timeLeftMs / 1000 - elapsed(S.champSelect))));
  if (S.valorantStore) set("store", hhmmss(Math.max(0, S.valorantStore.expiresInSec - elapsed(S.valorantStore))));
  if (S.readyCheck) {
    document.getElementById("ready-timer").textContent =
      Math.max(0, Math.ceil(S.readyCheck.timer - elapsed(S.readyCheck)));
  }
}

setInterval(tick, 250);

// ---------------------------------------------------------------- início

if (!currentRoute()) location.replace(store.get("lastGame") || "#/inicio");
render();
connect();
