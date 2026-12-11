import json
from pathlib import Path

from bridge.state import (
    URI_PHASE,
    URI_READY_CHECK,
    BridgeState,
    convert_champ_select,
    convert_queue,
    convert_ready_check,
    convert_summoner,
)

FIX = Path(__file__).resolve().parent.parent / "mock" / "fixtures"


def fixture(name):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


def test_summoner_riot_id():
    assert convert_summoner(fixture("summoner.json")) == "Jogador Teste#BR1"
    assert convert_summoner({"displayName": "Antigo"}) == "Antigo"
    assert convert_summoner(None) is None


def test_queue():
    assert convert_queue(fixture("search.json")) == {"type": "queue", "timeInQueue": 87, "estimated": 120}
    assert convert_queue({"searchState": "Invalid"}) is None
    assert convert_queue(None) is None


def test_ready_check_time_left():
    msg = convert_ready_check(fixture("ready_check.json"))
    assert msg == {"type": "readyCheck", "state": "InProgress", "response": "None", "timer": 7}
    assert convert_ready_check({"state": "InProgress", "timer": 30})["timer"] == 0
    assert convert_ready_check(None) is None


def test_champ_select_midway():
    msg = convert_champ_select(fixture("champ_select_midway.json"))
    assert msg["phase"] == "BAN_PICK"
    assert msg["timeLeftMs"] == 23000
    assert msg["localCellId"] == 2
    assert msg["myTeam"][0] == {
        "cellId": 0, "championId": 157, "intentId": 0, "position": "middle",
        "spells": [4, 12], "isActing": False,
    }
    assert msg["myTeam"][1]["intentId"] == 64
    assert msg["theirTeam"][1] == {"cellId": 6, "championId": 0, "isActing": True}
    # bans vazios na sessão -> derivados das ações concluídas
    assert msg["bans"] == {"mine": [55], "theirs": [86]}


def test_champ_select_prefers_bans_field():
    s = fixture("champ_select_midway.json")
    s["bans"] = {"myTeamBans": [1, 2], "theirTeamBans": [3]}
    assert convert_champ_select(s)["bans"] == {"mine": [1, 2], "theirs": [3]}


async def test_state_broadcasts_and_clears_on_phase_change():
    st = BridgeState()
    got = []

    async def listener(m):
        got.append(m)

    st.subscribe(listener)
    await st.set_lol_connected(True)
    await st.handle_lcu_event(URI_PHASE, "ReadyCheck")
    await st.handle_lcu_event(URI_READY_CHECK, fixture("ready_check.json"))
    assert st.ready_check["state"] == "InProgress"
    types = [m["type"] for m in st.snapshot()]
    assert "readyCheck" in types

    await st.handle_lcu_event(URI_PHASE, "ChampSelect")
    assert st.ready_check is None
    assert got[-1] == {"type": "phase", "phase": "ChampSelect"}


async def test_disconnect_resets():
    st = BridgeState()
    await st.set_lol_connected(True)
    await st.handle_lcu_event(URI_PHASE, "Matchmaking")
    await st.set_lol_connected(False)
    assert st.phase == "None" and st.queue is None and st.summoner is None


async def test_status_has_summoner_icon():
    st = BridgeState()
    await st.handle_lcu_event("/lol-summoner/v1/current-summoner", fixture("summoner.json"))
    assert st.status_message()["iconId"] == 29
    await st.set_lol_connected(True)
    await st.set_lol_connected(False)
    assert st.status_message()["iconId"] is None
