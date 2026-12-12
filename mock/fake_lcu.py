"""Simulador da LCU: Lobby -> Matchmaking -> ReadyCheck -> ChampSelect -> InProgress -> ...

Gera payloads no mesmo formato da LCU e passa por BridgeState.handle_lcu_event, então a
conversão de state.py também é exercitada. Serve também uma loja falsa do VALORANT
(com loja noturna) e uma "Sua Loja" falsa do LoL.

Quando houver gravações reais da Fase 0 (scripts/explore_lcu.py), dá para trocar os
payloads inventados aqui pelos gravados.
"""
from __future__ import annotations

import asyncio
import copy
import json
import random
from pathlib import Path

from bridge.state import (
    URI_CHAMP_SELECT,
    URI_PHASE,
    URI_READY_CHECK,
    URI_SEARCH,
    URI_SUMMONER,
    BridgeState,
    convert_lol_shop,
)

FIXTURES = Path(__file__).parent / "fixtures"

# Tempos encurtados para desenvolver a interface sem esperar.
LOBBY_S = 3
QUEUE_S = 10
READY_CHECK_S = 12
STEP_S = 2.5
IN_GAME_S = 15

POSITIONS = ["top", "jungle", "middle", "bottom", "utility"]
CHAMP_POOL = [266, 103, 84, 12, 32, 34, 1, 22, 136, 268, 432, 53, 63, 201, 51, 164, 69, 31,
              42, 122, 131, 119, 36, 245, 60, 28, 81, 9, 114, 105, 3, 41, 86, 150, 79, 104,
              120, 74, 420, 39, 427, 40, 59, 24, 126, 202, 222, 145, 429, 43, 30, 38, 55,
              10, 141, 85, 121, 203, 240, 96, 7, 64, 89, 876, 127, 236, 117, 99, 54, 90, 57]


def load_fixture(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class MockLcu:
    def __init__(self, state: BridgeState) -> None:
        self.state = state
        self._response = "None"
        self._responded = asyncio.Event()

    async def emit(self, uri: str, data) -> None:
        await self.state.handle_lcu_event(uri, data)

    # -- ações ------------------------------------------------------------
    async def accept(self) -> None:
        if self.state.phase == "ReadyCheck":
            self._response = "Accepted"
            self._responded.set()

    async def decline(self) -> None:
        if self.state.phase == "ReadyCheck":
            self._response = "Declined"
            self._responded.set()

    # -- ciclo ------------------------------------------------------------
    async def run(self) -> None:
        await asyncio.sleep(1)
        await self.state.set_lol_connected(True)
        await self.emit(URI_SUMMONER, load_fixture("summoner.json"))
        store = load_fixture("valorant_store.json")
        await self.state.set_valorant_store(store)
        shop = load_fixture("lol_yourshop.json")
        await self.state.set_lol_shop(convert_lol_shop(shop["status"], shop["offers"]))

        while True:
            await self.emit(URI_PHASE, "Lobby")
            await asyncio.sleep(LOBBY_S)
            await self._queue()
            if await self._ready_check():
                await self._champ_select()
                await self.emit(URI_PHASE, "InProgress")
                await asyncio.sleep(IN_GAME_S)
                await self.emit(URI_PHASE, "EndOfGame")
                await asyncio.sleep(LOBBY_S)

    async def _queue(self) -> None:
        await self.emit(URI_PHASE, "Matchmaking")
        for t in range(QUEUE_S):
            # A LCU real não manda a cada segundo; aqui manda a cada 5 s.
            if t % 5 == 0:
                await self.emit(URI_SEARCH, {
                    "searchState": "Searching", "timeInQueue": float(t),
                    "estimatedQueueTime": 95.0,
                })
            await asyncio.sleep(1)

    async def _ready_check(self) -> bool:
        self._response = "None"
        self._responded.clear()
        await self.emit(URI_PHASE, "ReadyCheck")
        for elapsed in range(READY_CHECK_S + 1):
            await self.emit(URI_READY_CHECK, {
                "state": "InProgress", "playerResponse": self._response, "timer": float(elapsed),
            })
            try:
                await asyncio.wait_for(self._responded.wait(), timeout=1)
            except asyncio.TimeoutError:
                continue
            break

        if self._response == "Accepted":
            await self.emit(URI_READY_CHECK, {"state": "InProgress", "playerResponse": "Accepted",
                                              "timer": float(elapsed)})
            await asyncio.sleep(2)
            await self.emit(URI_READY_CHECK, {"state": "EveryoneReady", "playerResponse": "Accepted",
                                              "timer": float(elapsed + 2)})
            await asyncio.sleep(1)
            await self.emit(URI_READY_CHECK, None)
            return True

        if self._response == "Declined":
            await self.emit(URI_READY_CHECK, {"state": "InProgress", "playerResponse": "Declined",
                                              "timer": float(elapsed)})
            await asyncio.sleep(1)
        await self.emit(URI_READY_CHECK, None)
        return False

    async def _champ_select(self) -> None:
        picks = random.sample(CHAMP_POOL, 20)
        ban_ids, pick_ids = picks[:10], picks[10:]
        session = copy.deepcopy(load_fixture("champ_select_empty.json"))
        for p in session["myTeam"]:
            p["assignedPosition"] = POSITIONS[p["cellId"]]
        cells = [p["cellId"] for p in session["myTeam"] + session["theirTeam"]]

        # Fase de bans: as 10 ações ao mesmo tempo.
        bans = [{"actorCellId": c, "championId": 0, "type": "ban", "completed": False,
                 "isInProgress": True, "id": i} for i, c in enumerate(cells)]
        session["actions"] = [bans]
        session["timer"] = {"phase": "BAN_PICK", "adjustedTimeLeftInPhase": 30000}
        await self.emit(URI_PHASE, "ChampSelect")
        await self.emit(URI_CHAMP_SELECT, session)
        await asyncio.sleep(STEP_S)
        for b, champ in zip(bans, ban_ids):
            b.update(championId=champ, completed=True, isInProgress=False)
        await self.emit(URI_CHAMP_SELECT, session)

        # Picks em ordem de draft: 1-2-2-2-2-1.
        order = [[0], [5, 6], [1, 2], [7, 8], [3, 4], [9]]
        by_cell = {p["cellId"]: p for p in session["myTeam"] + session["theirTeam"]}
        mine = {p["cellId"] for p in session["myTeam"]}
        it = iter(pick_ids)
        for group in order:
            actions = [{"actorCellId": c, "championId": 0, "type": "pick", "completed": False,
                        "isInProgress": True, "id": 100 + c} for c in group]
            session["actions"].append(actions)
            champs = {c: next(it) for c in group}
            for c in group:  # hover do meu time
                if c in mine:
                    by_cell[c]["championPickIntent"] = champs[c]
            session["timer"] = {"phase": "BAN_PICK", "adjustedTimeLeftInPhase": 27000}
            await self.emit(URI_CHAMP_SELECT, session)
            await asyncio.sleep(STEP_S)
            for a in actions:
                c = a["actorCellId"]
                a.update(championId=champs[c], completed=True, isInProgress=False)
                by_cell[c]["championId"] = champs[c]
                by_cell[c]["championPickIntent"] = 0
            await self.emit(URI_CHAMP_SELECT, session)

        session["timer"] = {"phase": "FINALIZATION", "adjustedTimeLeftInPhase": 6000}
        await self.emit(URI_CHAMP_SELECT, session)
        await asyncio.sleep(6)
        await self.emit(URI_CHAMP_SELECT, None)
