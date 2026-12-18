"use strict";
// Pocket Client: interface do celular. Vanilla JS, sem build step.

const CDRAGON_ICON = (id) =>
  `https://raw.communitydragon.org/latest/plugins/rcp-be-lol-game-data/global/default/v1/champion-icons/${id}.png`;
const DDRAGON = "https://ddragon.leagueoflegends.com/cdn";

const POSITIONS = { top: "Topo", jungle: "Selva", middle: "Meio", bottom: "Atirador", utility: "Suporte" };
const CS_PHASES = { PLANNING: "Planejamento", BAN_PICK: "Bans e picks", FINALIZATION: "Finalização", GAME_STARTING: "Iniciando" };
const QUEUE_RING = 2 * Math.PI * 120;
const READY_RING = 2 * Math.PI * 118;
const READY_SECONDS = 12;

// ---------------------------------------------------------------- ícones (SVG inline)

const I = {
  chevron: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M9 6l6 6-6 6"/></svg>`,
  user: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="8" r="4"/><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6"/></svg>`,
  check: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>`,
  x: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.8" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg>`,
  plug: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 2v5M15 2v5M6 7h12v4a6 6 0 0 1-12 0V7zM12 17v5"/></svg>`,
  wifi: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M2 9a15 15 0 0 1 20 0M5 12.5a10 10 0 0 1 14 0M8.5 16a5 5 0 0 1 7 0"/><circle cx="12" cy="19.5" r="1" fill="currentColor"/></svg>`,
  swords: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14.5 17.5L3 6V3h3l11.5 11.5M13 19l6-6M16 16l4 4M19 21l2-2M9.5 6.5L13 3h3v3l-3.5 3.5M5 14l-2 2 2 2 2-2"/></svg>`,
  moon: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>`,
  trophy: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M8 21h8M12 17v4M7 4h10v5a5 5 0 0 1-10 0V4zM7 6H4a3 3 0 0 0 3 4M17 6h3a3 3 0 0 1-3 4"/></svg>`,
  alert: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M12 3l10 18H2L12 3zM12 10v4M12 17.5v.5"/></svg>`,
  clock: `<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>`,
  link: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="6" y="2" width="12" height="20" rx="2.5"/><path d="M11 18h2"/><path d="M9.5 9.5l2 2 3.5-3.5"/></svg>`,
  download: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v12M7 10l5 5 5-5M5 21h14"/></svg>`,
  hex: `<svg class="emblem" viewBox="0 0 100 100" fill="none" stroke="#f0d595" stroke-width="3"><path d="M50 4l40 23v46L50 96 10 73V27z"/><path d="M50 20l26 15v30L50 80 24 65V35z"/><path d="M50 36l12 7v14l-12 7-12-7V43z" fill="#f0d595" fill-opacity=".4"/></svg>`,
  blade: `<svg class="emblem" viewBox="0 0 100 100" fill="none" stroke="#ff8a95" stroke-width="3"><path d="M8 20l42 64 42-64"/><path d="M28 20l22 34 22-34"/><path d="M44 20h12l-6 10z" fill="#ff8a95" fill-opacity=".5"/></svg>`,
};

// ---------------------------------------------------------------- armazenamento

const store = {
  get(k) { try { return localStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch { /* modo privado */ } },
};

// "local": página servida pelo PC (WebSocket direto, token do QR).
// "cloud": site da Cloudflare (pareamento por código, a nuvem repassa para o PC).
const MODE = document.querySelector('meta[name="pc-mode"]')?.content === "local" ? "local" : "cloud";

const params = new URLSearchParams(location.search);
if (params.get("t")) store.set("token", params.get("t"));
const TOKEN = params.get("t") || store.get("token") || "";

const pairing = {
  get() { try { return JSON.parse(store.get("pairing") || "null"); } catch { return null; } },
  set(v) { store.set("pairing", JSON.stringify(v)); },
  clear() { try { localStorage.removeItem("pairing"); } catch { /* modo privado */ } },
};

// ---------------------------------------------------------------- estado

const S = {
  connected: false,     // WebSocket aberto (com o PC, ou com a nuvem)
  bridgeOnline: false,  // no modo nuvem: o Pocket Client do PC está conectado à nuvem
  paired: MODE === "local" || !!pairing.get(),
  pairError: "",
  pairCode: "",
  pairBusy: false,
  status: { lol: false, valorant: false, summoner: null, iconId: null },
  phase: "None",
  queue: null,        // + receivedAt
  readyCheck: null,   // + receivedAt
  champSelect: null,  // + receivedAt, totalMs
  champions: { names: {}, aliases: {}, version: null },
  valorantStore: null, // + receivedAt
  lolShop: null,       // "Sua Loja" do LoL, quando o evento está aberto
  gameIcons: { lol: false, valorant: false },
};

// ---------------------------------------------------------------- WebSocket

let ws = null;
let retry = 0;
let reconnectTimer = 0;
let lastMessageAt = 0;   // qualquer coisa vinda do PC/nuvem (inclusive "pong")
let pendingAction = "";  // "accept"/"decline" tocado sem conexão: vai assim que reconectar

let pingTimer = 0;

function socketUrl() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  if (MODE === "local") return `${proto}://${location.host}/ws?t=${encodeURIComponent(TOKEN)}`;
  const p = pairing.get();
  return `${proto}://${location.host}/ws/phone?pc=${encodeURIComponent(p.pcId)}&token=${encodeURIComponent(p.token)}`;
}

function connect() {
  if (!S.paired) return;
  clearTimeout(reconnectTimer);
  const sock = new WebSocket(socketUrl());
  ws = sock;
  // Cada handler só age se esta ainda for a conexão atual (evita conexões duplicadas).
  sock.onopen = () => {
    if (sock !== ws) return sock.close();
    retry = 0;
    lastMessageAt = Date.now();
    setConnected(true);
    if (pendingAction) { sock.send(JSON.stringify({ type: pendingAction })); pendingAction = ""; }
    clearInterval(pingTimer);
    // Mantém a conexão viva (a nuvem responde "pong" sem gastar nada).
    if (MODE === "cloud") pingTimer = setInterval(() => sock.readyState === WebSocket.OPEN && sock.send("ping"), 25000);
  };
  sock.onmessage = (e) => {
    if (sock !== ws) return;
    lastMessageAt = Date.now();
    if (e.data === "pong") return;
    try { onMessage(JSON.parse(e.data)); } catch (err) { console.error(err); }
  };
  sock.onclose = (e) => {
    if (sock !== ws) return;
    clearInterval(pingTimer);
    setConnected(false);
    if (e.code === 4401) {  // pareamento apagado (pelo PC) ou inválido: pede código de novo
      unpair("Este celular foi desconectado do PC. Digite um novo código.");
      return;
    }
    reconnectTimer = setTimeout(connect, Math.min(10000, 500 * 2 ** retry++));
  };
  sock.onerror = () => sock.close();
}

// Reconecta já (sem esperar o tempo de espera crescente).
function reconnectNow() {
  if (!S.paired) return;
  if (ws && ws.readyState === WebSocket.CONNECTING) return;
  const old = ws;
  ws = null;  // a conexão antiga deixa de valer (os handlers dela param de agir)
  if (old && old.readyState <= WebSocket.OPEN) old.close();
  clearInterval(pingTimer);
  retry = 0;
  connect();
}

// Depois de o celular dormir, a conexão pode parecer aberta mas estar morta. Testa com um ping:
// sem resposta em 2,5 s, derruba e reconecta (e o estado atual, com a partida, chega de novo).
function checkConnection() {
  if (!ws || ws.readyState !== WebSocket.OPEN) { reconnectNow(); return; }
  const sentAt = Date.now();
  ws.send(MODE === "cloud" ? "ping" : JSON.stringify({ type: "ping" }));
  setTimeout(() => {
    if (ws && ws.readyState === WebSocket.OPEN && lastMessageAt < sentAt) reconnectNow();
  }, 2500);
}

document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible") checkConnection();
});
window.addEventListener("online", () => reconnectNow());

function unpair(message = "") {
  pairing.clear();
  S.paired = false;
  S.pairError = message;
  S.bridgeOnline = false;
  if (ws && ws.readyState <= WebSocket.OPEN) { ws.onclose = null; ws.close(); }
  setConnected(false);
}

async function submitCode(raw) {
  const code = String(raw || "").toUpperCase().replace(/[^A-Z0-9]/g, "");
  S.pairCode = code;
  if (code.length !== 6) { S.pairError = "O código tem 6 letras e números."; render(); return; }
  S.pairBusy = true; S.pairError = ""; render();
  try {
    const resp = await fetch("api/pair", {
      method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ code }),
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      S.pairError = resp.status === 429 ? "Muitas tentativas. Espere alguns minutos."
        : "Código inválido ou vencido. Confira o código no PC.";
    } else {
      pairing.set({ pcId: data.pcId, token: data.token });
      S.paired = true;
      location.hash = store.get("lastGame") || "#/inicio";
      connect();
    }
  } catch {
    S.pairError = "Sem internet. Confira a conexão e tente de novo.";
  }
  S.pairBusy = false;
  render();
}

function send(msg) {
  if (ws && ws.readyState === WebSocket.OPEN) { ws.send(JSON.stringify(msg)); return true; }
  return false;
}

// O PC está alcançável? (local: socket aberto; nuvem: socket aberto E PC conectado à nuvem)
const pcOnline = () => S.connected && (MODE === "local" || S.bridgeOnline);

function setConnected(on) {
  S.connected = on;
  render();
}

function renderConnection() {
  document.getElementById("conn").classList.toggle("on", pcOnline());
  const banner = document.getElementById("offline");
  const text = document.getElementById("offline-text");
  if (!S.paired) { banner.hidden = true; return; }
  if (!S.connected) {
    banner.hidden = false;
    text.textContent = MODE === "local" ? "Sem conexão com o PC. Tentando de novo…" : "Sem conexão com a internet. Tentando de novo…";
  } else if (!pcOnline()) {
    banner.hidden = false;
    text.textContent = "O Pocket Client está fechado no PC.";
  } else {
    banner.hidden = true;
  }
}

function onMessage(m) {
  const now = Date.now();
  switch (m.type) {
    case "status": S.status = m; break;
    case "phase":
      if (m.phase !== S.phase) S.phaseAt = now;
      S.phase = m.phase;
      if (m.phase !== "Matchmaking") S.queue = null;
      if (m.phase !== "ReadyCheck") S.readyCheck = null;
      if (m.phase !== "ChampSelect") S.champSelect = null;
      break;
    case "queue": S.queue = { ...m, receivedAt: now }; break;
    case "readyCheck": S.readyCheck = { ...m, receivedAt: now }; break;
    case "champSelect": {
      // Duração total da fase atual = maior tempo restante visto nela (para a barra).
      const prev = S.champSelect;
      const totalMs = prev && prev.phase === m.phase ? Math.max(prev.totalMs, m.timeLeftMs) : m.timeLeftMs;
      S.champSelect = { ...m, receivedAt: now, totalMs };
      break;
    }
    case "champions":
      S.champions = { names: m.names || {}, aliases: m.aliases || {}, version: m.version };
      break;
    case "valorantStore": S.valorantStore = { ...m, receivedAt: now }; break;
    case "lolShop": S.lolShop = m.active ? m : null; break;
    case "gameIcons": S.gameIcons = { lol: !!m.lol, valorant: !!m.valorant, images: m.images || {} }; break;
    case "bridge": S.bridgeOnline = !!m.online; break;
    default: return;
  }
  render();
}

// ---------------------------------------------------------------- rotas

const ROUTES = ["#/inicio", "#/lol", "#/valorant"];
const currentRoute = () => (ROUTES.includes(location.hash) ? location.hash : null);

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
const champName = (id) => S.champions.names[String(id)] || `Campeão ${id}`;

function champArt(id) {
  const alias = S.champions.aliases[String(id)];
  return alias ? `${DDRAGON}/img/champion/centered/${alias}_0.jpg` : CDRAGON_ICON(id);
}

function profileIcon() {
  const { iconId } = S.status;
  if (!iconId || !S.champions.version) return null;
  return `${DDRAGON}/${S.champions.version}/img/profileicon/${iconId}.png`;
}

function hero(icon, eyebrow, title, sub, { dots = false } = {}) {
  return `<section class="hero">
    <div class="icon">${I[icon]}</div>
    <div class="eyebrow">${eyebrow}</div>
    <h2>${title}</h2>
    ${sub ? `<p>${sub}</p>` : ""}
    ${dots ? `<div class="dots"><i></i><i></i><i></i></div>` : ""}
  </section>`;
}

// ---------------------------------------------------------------- render

let lastScreen = "";
let lastHtml = "";
let enterTimer = 0;

function render() {
  const route = currentRoute() || "#/inicio";
  const titles = { "#/inicio": "Pocket Client", "#/lol": "League of Legends", "#/valorant": "Valorant" };
  document.getElementById("title").textContent = S.paired ? titles[route] : "Pocket Client";
  document.getElementById("back").hidden = route === "#/inicio" || !S.paired;
  document.body.dataset.theme = route === "#/valorant" && S.paired ? "valorant" : "lol";
  renderConnection();

  let html;
  let screen = route;
  if (!S.paired) {
    screen = "pair";
    html = renderPair();
  } else if (route === "#/lol") {
    screen += ":" + (S.status.lol ? S.phase : "off");
    html = renderLol();
  } else if (route === "#/valorant") {
    html = renderValorant();
  } else {
    html = renderHome();
  }

  // Só mexe no DOM quando algo mudou (as animações não reiniciam à toa).
  if (html !== lastHtml) {
    $view.innerHTML = html;
    lastHtml = html;
  }
  if (screen !== lastScreen) {
    // Animação de entrada só na troca de tela. A classe sai logo depois, senão cada
    // mensagem nova (que recria os elementos) faria a tela "piscar" de novo.
    $view.classList.remove("enter");
    void $view.offsetWidth;
    $view.classList.add("enter");
    clearTimeout(enterTimer);
    enterTimer = setTimeout(() => $view.classList.remove("enter"), 700);
    lastScreen = screen;
  }

  renderReadyCheck();
  tick();
}

// Ícone do jogo instalado no PC (servido pela ponte). Sem ele, fica o emblema genérico.
function gameIconSrc(game) {
  if (!S.gameIcons[game]) return null;
  return S.gameIcons.images?.[game] || (MODE === "local" ? `game-icon/${game}.png` : null);
}

function gameIcon(game) {
  const src = gameIconSrc(game);
  return src ? `<img class="logo" src="${src}" alt="">` : "";
}

function gameEmblem(game, fallback) {
  const src = gameIconSrc(game);
  return src ? `<img class="emblem photo" src="${src}" alt="">` : fallback;
}

function renderHome() {
  const icon = profileIcon();
  const name = S.status.summoner;
  let lol = S.status.lol
    ? `<span class="chip ok"><i></i>Cliente aberto</span>`
    : `<span class="chip"><i></i>Cliente fechado</span>`;
  if (lolShop()) lol += `<span class="chip shop"><i></i>Sua Loja aberta</span>`;
  const vs = S.valorantStore;
  let val = `<span class="chip"><i></i>Riot Client fechado</span>`;
  if (vs && vs.error) val = `<span class="chip warn"><i></i>Loja indisponível</span>`;
  else if (vs && vs.skins) {
    val = vs.source === "live"
      ? `<span class="chip ok"><i></i>Loja disponível</span>`
      : `<span class="chip warn"><i></i>Loja de hoje salva</span>`;
  }
  if (nightMarket()) val += `<span class="chip night"><i></i>Loja noturna aberta</span>`;
  return `
    <div class="hello">
      <div class="avatar">${icon ? `<img src="${icon}" alt="">` : I.user}</div>
      <div>
        <div class="eyebrow">${name ? "Bem-vindo de volta" : "Pocket Client"}</div>
        <h2>${name ? esc(name.split("#")[0]) : "Escolha o jogo"}</h2>
      </div>
    </div>
    <div class="cards">
      <button class="game lol" onclick="location.hash='#/lol'">
        ${gameEmblem("lol", I.hex)}<span class="go">${I.chevron}</span>
        <div class="card-top">${gameIcon("lol")}<div class="eyebrow">Fila e seleção</div></div>
        <h3>League of<br>Legends</h3>
        ${lol}
      </button>
      <button class="game val" onclick="location.hash='#/valorant'">
        ${gameEmblem("valorant", I.blade)}<span class="go">${I.chevron}</span>
        <div class="card-top">${gameIcon("valorant")}<div class="eyebrow">Loja do dia</div></div>
        <h3>Valorant</h3>
        ${val}
      </button>
    </div>
    ${renderHomeFooter()}`;
}

function renderHomeFooter() {
  if (MODE !== "cloud") return "";
  const standalone = matchMedia("(display-mode: standalone)").matches || navigator.standalone;
  const ios = /iphone|ipad|ipod/i.test(navigator.userAgent);
  let install = "";
  if (!standalone && installPrompt) {
    install = `<button class="install" onclick="installApp()">${I.download}<span><b>Instalar o app</b><small>Abre direto da tela inicial, sem navegador</small></span></button>`;
  } else if (!standalone && ios) {
    install = `<div class="install">${I.download}<span><b>Instalar no iPhone</b><small>Toque em Compartilhar e depois em "Adicionar à Tela de Início"</small></span></div>`;
  }
  return `<footer class="home-foot">
    ${install}
    <button class="link" onclick="confirmUnpair()">Desconectar este celular do PC</button>
  </footer>`;
}

function confirmUnpair() {
  if (confirm("Desconectar este celular? Para usar de novo, vai precisar do código do PC.")) unpair();
}

function renderPair() {
  const prefill = esc(S.pairCode || params.get("code") || "");
  return `
    <section class="pair">
      <div class="pair-icon">${I.link}</div>
      <div class="eyebrow">Primeira vez neste celular</div>
      <h2>Conecte ao seu PC</h2>
      <p class="muted">Abra o <b>Pocket Client</b> no computador e digite o código que aparece lá.</p>
      <form id="pair-form" onsubmit="event.preventDefault(); submitCode(this.code.value)">
        <input name="code" class="code-input" value="${prefill}" maxlength="7" autocomplete="one-time-code"
               autocapitalize="characters" autocorrect="off" spellcheck="false" placeholder="ABC123"
               inputmode="text" aria-label="Código de 6 caracteres" ${S.pairBusy ? "disabled" : ""}>
        <button class="btn-primary" ${S.pairBusy ? "disabled" : ""}>${S.pairBusy ? "Conectando…" : "Conectar"}</button>
      </form>
      <p class="pair-error" role="alert">${esc(S.pairError)}</p>
      <p class="pair-note">Só precisa fazer isso uma vez. Depois o celular conecta sozinho, até pelo 4G.</p>
      <p class="pair-download">Ainda não tem o programa no PC? No computador, abra
        <b>${esc(location.host)}/download</b></p>
    </section>`;
}

function renderLol() {
  const main = renderLolMain();
  // A Sua Loja salva aparece até com o LoL fechado.
  const showShop = pcOnline() && !["ChampSelect", "ReadyCheck"].includes(S.phase);
  return showShop ? main + renderLolShop() : main;
}

function renderLolMain() {
  if (!S.connected) return hero("wifi", "Conectando", MODE === "local" ? "Procurando o PC…" : "Conectando…",
    MODE === "local" ? "Confira se o Pocket Client está aberto no computador." : "Confira a internet do celular.", { dots: true });
  if (!pcOnline()) return hero("plug", "PC desligado", "Abra o Pocket Client no PC", "Assim que ele abrir, o celular conecta sozinho. Não precisa digitar o código de novo.", { dots: true });
  if (!S.status.lol) return hero("plug", "Aguardando", "Abra o LoL no PC", "Assim que o cliente abrir, a conexão é automática.", { dots: true });

  switch (S.phase) {
    case "Matchmaking": return renderQueue();
    case "ReadyCheck": return hero("check", "Partida encontrada", "Responda rápido!", "Use o botão ACEITAR na tela cheia.");
    case "ChampSelect": return renderChampSelect();
    case "InProgress":
    case "Reconnect":
    case "GameStart":
      return hero("swords", "Em partida", "Boa partida!", "Volte aqui quando acabar.");
    case "WaitingForStats":
    case "PreEndOfGame":
    case "EndOfGame":
      return hero("trophy", "Fim de jogo", "Partida encerrada", "Quando entrar na fila de novo, o cronômetro aparece aqui.");
    default:
      return hero("moon", S.phase === "Lobby" ? "No lobby" : "Tudo calmo", "Pronto para jogar",
        `${S.status.summoner ? `Conectado como <b>${esc(S.status.summoner)}</b>. ` : ""}Entre na fila no PC e largue o mouse.`);
  }
}

function renderQueue() {
  const est = S.queue?.estimated;
  return `
    <section class="queue">
      <div class="eyebrow">Procurando partida</div>
      <div class="ring-wrap">
        <svg class="ring" viewBox="0 0 264 264" aria-hidden="true">
          <circle class="track" cx="132" cy="132" r="120" fill="none" stroke-width="8"/>
          <circle class="bar" data-tick="queue-ring" cx="132" cy="132" r="120" fill="none" stroke-width="8"
                  stroke-dasharray="${QUEUE_RING}" stroke-dashoffset="${QUEUE_RING}"/>
        </svg>
        <div class="ring-center">
          <div class="time num" data-tick="queue">00:00</div>
          ${est ? `<div class="est">${I.clock}<span>estimado ${mmss(est)}</span></div>` : ""}
        </div>
      </div>
      <p class="tip">Pode largar o PC. O celular vibra quando achar a partida.</p>
    </section>`;
}

function renderChampSelect() {
  const cs = S.champSelect;
  if (!cs) return hero("swords", "Seleção de campeões", "Carregando…", "", { dots: true });

  const bans = (list) => {
    const items = [...list];
    while (items.length < 5) items.push(0);
    return items.slice(0, 5).map((id) => id
      ? `<span class="ban on"><img src="${CDRAGON_ICON(id)}" alt="${esc(champName(id))}" loading="lazy"></span>`
      : `<span class="ban"></span>`).join("");
  };

  const slot = (p, mine) => {
    const isMe = mine && p.cellId === cs.localCellId;
    const intent = mine && !p.championId && p.intentId;
    const id = p.championId || (intent ? p.intentId : 0);
    const name = id ? champName(id) : p.isActing ? "Escolhendo…" : "Aguardando";
    // A posição some quando há algo mais útil a dizer (cabe numa linha só).
    let sub = mine ? (POSITIONS[p.position] || "") : "";
    if (intent) sub = "Pensando";
    if (isMe) sub = sub ? `Você · ${sub}` : "Você";
    const cls = ["slot", id ? "" : "empty", intent ? "intent" : "", p.isActing ? "acting" : "", isMe ? "me" : ""].join(" ");
    const bg = id ? ` style="background-image:url('${champArt(id)}')"` : "";
    return `<div class="${cls}"${bg}><div class="info">
      <div class="name">${esc(name)}</div>${sub ? `<div class="sub">${esc(sub)}</div>` : ""}
    </div></div>`;
  };

  return `
    <div class="cs-head">
      <div><div class="eyebrow">Seleção de campeões</div><h2>${CS_PHASES[cs.phase] || esc(cs.phase)}</h2></div>
      <div class="cs-timer num" data-tick="cs">0</div>
    </div>
    <div class="timebar"><i data-tick="cs-bar"></i></div>
    <div class="bans"><div class="side">${bans(cs.bans.mine)}</div><div class="side">${bans(cs.bans.theirs)}</div></div>
    <div class="teams">
      <div class="mine"><p class="team-label">Seu time</p>${cs.myTeam.map((p) => slot(p, true)).join("")}</div>
      <div class="theirs"><p class="team-label">Inimigos</p>${cs.theirTeam.map((p) => slot(p, false)).join("")}</div>
    </div>`;
}

function renderValorant() {
  const st = S.valorantStore;
  if (!st || st.closed) return hero("plug", "Loja do dia", "Riot Client fechado",
    "Abra o Riot Client no PC (não precisa abrir o jogo). Depois a loja fica salva até o fim do dia.") + renderNightMarket();
  if (st.error) return hero("alert", "Loja do dia", "Não deu para ler a loja",
    "A Riot mudou algo. Aguarde uma atualização do Pocket Client.") + renderNightMarket();

  const saved = st.source === "cache" && st.savedAt
    ? `<span class="chip warn"><i></i>Salva às ${esc(new Date(st.savedAt).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" }))}</span>`
    : `<span class="chip ok"><i></i>Ao vivo</span>`;
  const skins = st.skins.map((s) => `
    <div class="skin">
      <div class="meta">
        <div class="name">${esc(s.name)}</div>
        <div class="price"><i>VP</i>${Number(s.priceVP).toLocaleString("pt-BR")}</div>
      </div>
      <div class="art">${s.image ? `<img src="${esc(s.image)}" alt="" loading="lazy">` : `<span class="ph">sem imagem</span>`}</div>
    </div>`).join("");
  return `
    <section class="store-hero">
      ${saved}
      <div class="eyebrow">Próxima loja em</div>
      <div class="count num" data-tick="store">--:--:--</div>
    </section>
    <div class="skins">${skins}</div>
    ${renderNightMarket()}`;
}

// ---------------------------------------------------------------- "Sua Loja" (LoL)

const ysRevealed = new Set(JSON.parse(localStorage.getItem("ysRevealed") || "[]"));

function lolShop() {
  const sh = S.lolShop;
  return sh && sh.active && (!sh.endsAt || sh.endsAt > Date.now()) ? sh : null;
}

function revealYs(id) {
  if (id === "*") lolShop()?.offers.forEach((o) => o.skinName && ysRevealed.add(o.id));
  else ysRevealed.add(id);
  localStorage.setItem("ysRevealed", JSON.stringify([...ysRevealed].slice(-60)));
  render();
}

function skinArt(o) {
  const alias = S.champions.aliases[String(o.championId)];
  if (!alias || !o.skinId) return "";
  return `${DDRAGON}/img/champion/centered/${alias}_${o.skinId % 1000}.jpg`;
}

function renderLolShop() {
  const sh = lolShop();
  if (!sh) return "";
  const isHidden = (o) => !o.revealed && !ysRevealed.has(o.id);
  const canReveal = sh.offers.some((o) => isHidden(o) && o.skinName);
  const cards = sh.offers.map((o) => {
    if (isHidden(o)) {
      return o.skinName
        ? `<button class="ys-card hidden" onclick="revealYs('${esc(o.id)}')" aria-label="Revelar oferta">
             <span class="ys-q">?</span><span class="ys-tap">Toque para revelar</span></button>`
        : `<div class="ys-card hidden"><span class="ys-q">?</span><span class="ys-tap">Revele no cliente do LoL</span></div>`;
    }
    const art = skinArt(o);
    return `
      <div class="ys-card${o.owned ? " owned" : ""}">
        ${art ? `<img class="ys-art" src="${art}" alt="" loading="lazy">` : ""}
        <div class="ys-shade"></div>
        ${o.discount ? `<span class="ys-off">-${o.discount}%</span>` : ""}
        <div class="ys-info">
          <div class="ys-name">${esc(o.skinName)}</div>
          ${o.owned ? `<div class="ys-owned">Você já tem</div>`
            : `<div class="ys-prices"><s>${Number(o.originalPrice).toLocaleString("pt-BR")}</s>
                 <span class="rp">${Number(o.price).toLocaleString("pt-BR")} RP</span></div>`}
        </div>
      </div>`;
  }).join("");
  return `
    <section class="ys">
      <div class="ys-head">
        <div>
          <div class="eyebrow">${esc(sh.name && !/^YS/i.test(sh.name) ? sh.name : "Sua Loja")}</div>
          ${sh.endsAt ? `<div class="ys-left">Acaba em <b class="num" data-tick="ys">--</b></div>` : ""}
          ${sh.source === "cache" && sh.savedAt ? `<div class="ys-saved">Salva às ${esc(new Date(sh.savedAt).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" }))} · abra o LoL para atualizar</div>` : ""}
        </div>
        ${canReveal ? `<button class="ys-all" onclick="revealYs('*')">Revelar todas</button>` : ""}
      </div>
      <div class="ys-grid">${cards}</div>
      <p class="ys-note">Revelar aqui não vira as cartas no cliente.</p>
    </section>`;
}

// ---------------------------------------------------------------- loja noturna (VALORANT)

const revealed = new Set(JSON.parse(localStorage.getItem("nmRevealed") || "[]"));

function nightMarket() {
  const nm = S.valorantStore?.nightMarket;
  return nm && nm.expiresAt > Date.now() ? nm : null;
}

function revealOffer(uuid) {
  if (uuid === "*") nightMarket()?.offers.forEach((o) => revealed.add(o.uuid));
  else revealed.add(uuid);
  localStorage.setItem("nmRevealed", JSON.stringify([...revealed].slice(-60)));
  render();
}

function renderNightMarket() {
  const nm = nightMarket();
  if (!nm) return "";
  const hidden = nm.offers.filter((o) => !o.seen && !revealed.has(o.uuid)).length;
  const cards = nm.offers.map((o) => {
    if (!o.seen && !revealed.has(o.uuid)) {
      return `
        <button class="nm-card hidden" onclick="revealOffer('${esc(o.uuid)}')" aria-label="Revelar oferta">
          <span class="nm-q">?</span><span class="nm-tap">Toque para revelar</span>
        </button>`;
    }
    return `
      <div class="nm-card">
        <span class="nm-off">-${o.discount}%</span>
        <div class="nm-art">${o.image ? `<img src="${esc(o.image)}" alt="" loading="lazy">` : ""}</div>
        <div class="nm-name">${esc(o.name)}</div>
        <div class="nm-prices"><s>${Number(o.basePrice).toLocaleString("pt-BR")}</s>
          <span class="price"><i>VP</i>${Number(o.price).toLocaleString("pt-BR")}</span></div>
      </div>`;
  }).join("");
  return `
    <section class="nm">
      <div class="nm-head">
        <div>
          <div class="eyebrow">Loja noturna</div>
          <div class="nm-left">Acaba em <b class="num" data-tick="night">--</b></div>
        </div>
        ${hidden ? `<button class="nm-all" onclick="revealOffer('*')">Revelar todas</button>` : ""}
      </div>
      <div class="nm-grid">${cards}</div>
      <p class="nm-note">Revelar aqui não vira as cartas no jogo.</p>
    </section>`;
}

// ---------------------------------------------------------------- partida encontrada (overlay)

let lastReadyActive = false;
let lastReadyResponse = "";

// Ready check atual. Se só chegou a fase (o detalhe atrasou ou se perdeu na reconexão), o botão
// aparece do mesmo jeito: o aceitar não depende desse detalhe.
function currentReadyCheck() {
  if (S.phase !== "ReadyCheck") return null;
  return S.readyCheck || { state: "InProgress", response: "None", timer: READY_SECONDS, receivedAt: S.phaseAt || Date.now() };
}

function renderReadyCheck() {
  const rc = currentReadyCheck();
  const active = pcOnline() && S.status.lol && rc && rc.state === "InProgress";
  document.getElementById("ready").hidden = !active;

  if (active && !lastReadyActive && navigator.vibrate) navigator.vibrate([400, 200, 400, 200, 400]);
  lastReadyActive = !!active;
  if (!active) { lastReadyResponse = ""; return; }
  if (rc.response === lastReadyResponse) return;
  lastReadyResponse = rc.response;

  const btn = document.getElementById("accept");
  const status = document.getElementById("ready-status");
  const answered = rc.response === "Accepted" || rc.response === "Declined";
  btn.className = "btn-accept" + (answered ? " done" : "") + (rc.response === "Declined" ? " declined" : "");
  btn.disabled = answered;
  btn.innerHTML = answered
    ? (rc.response === "Accepted" ? I.check : I.x)
    : `<b>ACEITAR</b><span id="ready-timer" class="num">${READY_SECONDS}</span>`;
  document.getElementById("decline").hidden = answered;
  status.textContent = rc.response === "Accepted" ? "Aceito! Aguardando os outros…"
    : rc.response === "Declined" ? "Partida recusada" : "";
  if (answered) clearTimeout(answerTimer);
}

// Toque em ACEITAR/Recusar: manda na hora; sem conexão, guarda e manda ao reconectar.
// Se o PC não confirmar em 3 s, avisa para tocar de novo e testa a conexão.
let answerTimer = 0;
function answer(action) {
  const status = document.getElementById("ready-status");
  if (!send({ type: action })) {
    pendingAction = action;
    status.textContent = "Reconectando ao PC…";
    reconnectNow();
  } else {
    status.textContent = action === "accept" ? "Aceitando…" : "Recusando…";
  }
  if (navigator.vibrate) navigator.vibrate(30);
  clearTimeout(answerTimer);
  answerTimer = setTimeout(() => {
    const rc = currentReadyCheck();
    if (rc && rc.response === "None") {
      status.textContent = "O PC ainda não confirmou. Toque de novo.";
      checkConnection();
    }
  }, 3000);
}

document.getElementById("accept").onclick = () => answer("accept");
document.getElementById("decline").onclick = () => answer("decline");

// ---------------------------------------------------------------- contadores locais

function daysLeft(endMs) {
  const left = Math.max(0, (endMs - Date.now()) / 1000);
  const days = Math.floor(left / 86400);
  return (days ? `${days}d ` : "") + hhmmss(left % 86400);
}

// expiresAt é absoluto (vale mesmo para a loja guardada na nuvem); a fixture do mock só tem expiresInSec.
function storeSecondsLeft(st) {
  const left = st.expiresAt ? (st.expiresAt - Date.now()) / 1000 : st.expiresInSec - elapsed(st);
  return Math.max(0, left);
}

function tick() {
  const q = (key) => document.querySelector(`[data-tick="${key}"]`);
  const text = (key, value) => { const el = q(key); if (el) el.textContent = value; };

  if (S.queue) {
    const t = S.queue.timeInQueue + elapsed(S.queue);
    text("queue", mmss(t));
    const ring = q("queue-ring");
    if (ring && S.queue.estimated) {
      const p = Math.min(1, t / S.queue.estimated);
      ring.setAttribute("stroke-dashoffset", String(QUEUE_RING * (1 - p)));
    }
  }

  if (S.champSelect) {
    const left = Math.max(0, S.champSelect.timeLeftMs / 1000 - elapsed(S.champSelect));
    const el = q("cs");
    if (el) { el.textContent = Math.ceil(left); el.classList.toggle("low", left <= 10 && left > 0); }
    const bar = q("cs-bar");
    if (bar) bar.style.transform = `scaleX(${S.champSelect.totalMs ? left / (S.champSelect.totalMs / 1000) : 0})`;
  }

  if (S.valorantStore?.skins) text("store", hhmmss(storeSecondsLeft(S.valorantStore)));
  const nm = nightMarket();
  if (nm) text("night", daysLeft(nm.expiresAt));
  const ys = lolShop();
  if (ys?.endsAt) text("ys", daysLeft(ys.endsAt));

  const rcNow = currentReadyCheck();
  if (rcNow) {
    const left = Math.max(0, rcNow.timer - elapsed(rcNow));
    const t = document.getElementById("ready-timer");
    if (t) t.textContent = Math.ceil(left);
    document.getElementById("ready-ring").setAttribute("stroke-dashoffset", String(READY_RING * (1 - left / READY_SECONDS)));
  }
}

setInterval(tick, 250);

// ---------------------------------------------------------------- início

// ---------------------------------------------------------------- app instalável

let installPrompt = null;
window.addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); installPrompt = e; lastHtml = ""; render(); });
window.addEventListener("appinstalled", () => { installPrompt = null; lastHtml = ""; render(); });

async function installApp() {
  if (!installPrompt) return;
  installPrompt.prompt();
  await installPrompt.userChoice.catch(() => null);
  installPrompt = null;
  lastHtml = "";
  render();
}

if (MODE === "cloud" && "serviceWorker" in navigator && window.isSecureContext) {
  navigator.serviceWorker.register("sw.js").catch(() => { /* sem app offline, segue normal */ });
}

// ---------------------------------------------------------------- início

if (!currentRoute()) location.replace(store.get("lastGame") || "#/inicio");
render();
connect();

// Link do QR do painel do PC (…/?code=ABC123): conecta sem digitar nada.
if (MODE === "cloud" && params.get("code")) {
  const code = params.get("code");
  history.replaceState(null, "", location.pathname + location.hash);
  if (!S.paired) submitCode(code);
}
