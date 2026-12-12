"""Estado atual + conversão do JSON da LCU para o protocolo próprio (seção 6 do plano).

As funções convert_* são puras (testadas em tests/test_state.py). A classe BridgeState
guarda o último estado e avisa os inscritos (o servidor WebSocket) a cada mudança.
"""
from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any, Awaitable, Callable

# O ready check recusa sozinho após ~12 s. O campo `timer` da LCU parece ser o tempo
# decorrido. CONFERIR na Fase 0 com uma gravação real.
READY_CHECK_SECONDS = 12

URI_PHASE = "/lol-gameflow/v1/gameflow-phase"
URI_SEARCH = "/lol-matchmaking/v1/search"
URI_READY_CHECK = "/lol-matchmaking/v1/ready-check"
URI_CHAMP_SELECT = "/lol-champ-select/v1/session"
URI_SUMMONER = "/lol-summoner/v1/current-summoner"

WATCHED_URIS = (URI_PHASE, URI_SEARCH, URI_READY_CHECK, URI_CHAMP_SELECT, URI_SUMMONER)
# "Sua Loja" do LoL (evento de poucas semanas por ano). Só leitura: nunca revelar nem comprar.
URI_YOURSHOP_STATUS = "/lol-yourshop/v1/status"
URI_YOURSHOP_OFFERS = "/lol-yourshop/v1/offers"
LOL_SHOP_CLOSED = {"type": "lolShop", "active": False}

Message = dict[str, Any]


# --------------------------------------------------------------------------- conversões

def convert_summoner(data: dict | None) -> str | None:
    if not data:
        return None
    name = data.get("gameName")
    tag = data.get("tagLine")
    if name and tag:
        return f"{name}#{tag}"
    return name or data.get("displayName")


def convert_queue(search: dict | None) -> Message | None:
    if not search or search.get("searchState") not in ("Searching", "Found"):
        return None
    return {
        "type": "queue",
        "timeInQueue": int(search.get("timeInQueue") or 0),
        "estimated": int(search.get("estimatedQueueTime") or 0),
    }


def convert_ready_check(rc: dict | None) -> Message | None:
    if not rc or rc.get("state") in (None, "Invalid"):
        return None
    elapsed = float(rc.get("timer") or 0)
    return {
        "type": "readyCheck",
        "state": rc.get("state"),
        "response": rc.get("playerResponse", "None"),
        "timer": max(0, round(READY_CHECK_SECONDS - elapsed)),
    }


def convert_champ_select(s: dict | None) -> Message | None:
    if not s:
        return None

    my_team = s.get("myTeam") or []
    their_team = s.get("theirTeam") or []
    my_cells = {p.get("cellId") for p in my_team}

    acting: set[int] = set()
    derived_bans: dict[str, list[int]] = {"mine": [], "theirs": []}
    for group in s.get("actions") or []:
        for a in group:
            if a.get("isInProgress") and not a.get("completed"):
                acting.add(a.get("actorCellId"))
            if a.get("type") == "ban" and a.get("completed"):
                side = "mine" if a.get("actorCellId") in my_cells else "theirs"
                derived_bans[side].append(int(a.get("championId") or 0))

    def mine(p: dict) -> Message:
        return {
            "cellId": p.get("cellId"),
            "championId": int(p.get("championId") or 0),
            "intentId": int(p.get("championPickIntent") or 0),
            "position": p.get("assignedPosition") or "",
            "spells": [p.get("spell1Id"), p.get("spell2Id")],
            "isActing": p.get("cellId") in acting,
        }

    def theirs(p: dict) -> Message:
        return {
            "cellId": p.get("cellId"),
            "championId": int(p.get("championId") or 0),
            "isActing": p.get("cellId") in acting,
        }

    bans = s.get("bans") or {}
    my_bans = list(bans.get("myTeamBans") or []) or derived_bans["mine"]
    their_bans = list(bans.get("theirTeamBans") or []) or derived_bans["theirs"]

    timer = s.get("timer") or {}
    return {
        "type": "champSelect",
        "phase": timer.get("phase", ""),
        "timeLeftMs": int(timer.get("adjustedTimeLeftInPhase") or 0),
        "localCellId": s.get("localPlayerCellId"),
        "myTeam": [mine(p) for p in my_team],
        "theirTeam": [theirs(p) for p in their_team],
        "bans": {"mine": my_bans, "theirs": their_bans},
    }


def _iso_ms(value: Any) -> int | None:
    if not value:
        return None
    try:
        return int(datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp() * 1000)
    except ValueError:
        return None


def convert_lol_shop(status: Any, offers: Any) -> Message:
    """/lol-yourshop/v1/status + /offers -> mensagem 'lolShop' do celular."""
    if not isinstance(status, dict) or not status.get("hubEnabled") or not isinstance(offers, list) or not offers:
        return dict(LOL_SHOP_CLOSED)
    items = []
    for o in offers:
        original = int(o.get("originalPrice") or 0)
        price = int(o.get("discountPrice") or 0)
        items.append({
            "id": str(o.get("id") or ""),
            "skinName": o.get("skinName") or "",
            "championId": o.get("championId"),
            "skinId": o.get("skinId"),
            "originalPrice": original,
            "price": price,
            "discount": round(100 * (1 - price / original)) if original and price else 0,
            "owned": bool(o.get("owned")),
            "revealed": bool(o.get("revealed")),
            "expiresAt": _iso_ms(o.get("expirationDate")),
        })
    return {"type": "lolShop", "active": True, "name": status.get("name") or "",
            "endsAt": _iso_ms(status.get("endTime")), "offers": items}


# --------------------------------------------------------------------------- estado

Listener = Callable[[Message], Awaitable[None]]


class BridgeState:
    def __init__(self) -> None:
        self.lol = False
        self.valorant = False
        self.summoner: str | None = None
        self.summoner_icon: int | None = None
        self.phase = "None"
        self.queue: Message | None = None
        self.ready_check: Message | None = None
        self.champ_select: Message | None = None
        self.champions: Message | None = None
        self.valorant_store: Message | None = None
        self.lol_shop: Message | None = None
        self.game_icons: Message | None = None
        self.relay: Message | None = None  # só para o painel do PC (não vai para a nuvem)
        self._listeners: set[Listener] = set()

    # -- inscrição -------------------------------------------------------
    def subscribe(self, fn: Listener) -> None:
        self._listeners.add(fn)

    def unsubscribe(self, fn: Listener) -> None:
        self._listeners.discard(fn)

    async def _emit(self, msg: Message | None) -> None:
        if msg is None:
            return
        await asyncio.gather(*(fn(msg) for fn in list(self._listeners)), return_exceptions=True)

    # -- snapshot --------------------------------------------------------
    def status_message(self) -> Message:
        return {"type": "status", "lol": self.lol, "valorant": self.valorant,
                "summoner": self.summoner, "iconId": self.summoner_icon}

    def snapshot(self) -> list[Message]:
        msgs: list[Message] = [self.status_message(), {"type": "phase", "phase": self.phase}]
        for m in (self.champions, self.game_icons, self.queue, self.ready_check, self.champ_select,
                  self.valorant_store, self.lol_shop, self.relay):
            if m:
                msgs.append(m)
        return msgs

    # -- mudanças --------------------------------------------------------
    async def set_lol_connected(self, connected: bool) -> None:
        if connected == self.lol:
            return
        self.lol = connected
        if not connected:
            self.summoner = self.summoner_icon = None
            self.queue = self.ready_check = self.champ_select = None
            self.phase = "None"
            await self._emit({"type": "phase", "phase": self.phase})
            if self.lol_shop and self.lol_shop.get("active"):
                # A Sua Loja continua valendo com o LoL fechado: fica como "salva".
                await self.set_lol_shop({**self.lol_shop, "source": "cache"})
        await self._emit(self.status_message())

    async def set_champions(self, msg: Message) -> None:
        self.champions = msg
        await self._emit(msg)

    async def set_game_icons(self, msg: Message) -> None:
        self.game_icons = msg
        await self._emit(msg)

    async def set_relay(self, msg: Message) -> None:
        self.relay = msg
        await self._emit(msg)

    async def set_lol_shop(self, msg: Message) -> None:
        self.lol_shop = msg
        await self._emit(msg)

    async def set_valorant_store(self, msg: Message | None) -> None:
        self.valorant_store = msg
        self.valorant = bool(msg and msg.get("skins"))
        await self._emit(self.status_message())
        await self._emit(msg)

    async def handle_lcu_event(self, uri: str, data: Any) -> None:
        """Ponto único de entrada dos eventos da LCU (real ou mock)."""
        if uri == URI_PHASE:
            self.phase = data or "None"
            if self.phase != "Matchmaking":
                self.queue = None
            if self.phase != "ReadyCheck":
                self.ready_check = None
            if self.phase != "ChampSelect":
                self.champ_select = None
            await self._emit({"type": "phase", "phase": self.phase})
        elif uri == URI_SEARCH:
            self.queue = convert_queue(data)
            await self._emit(self.queue)
        elif uri == URI_READY_CHECK:
            self.ready_check = convert_ready_check(data)
            await self._emit(self.ready_check)
        elif uri == URI_CHAMP_SELECT:
            self.champ_select = convert_champ_select(data)
            await self._emit(self.champ_select)
        elif uri == URI_SUMMONER:
            self.summoner = convert_summoner(data)
            self.summoner_icon = (data or {}).get("profileIconId")
            await self._emit(self.status_message())
