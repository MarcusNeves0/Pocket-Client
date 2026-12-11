import json

import pytest

from bridge import riotclient, valorant
from bridge.state import BridgeState
from bridge.valorant import ValorantWatcher, parse_storefront, shard_for_region, shard_from_log

VP = valorant.VP

STOREFRONT = {
    "SkinsPanelLayout": {
        "SingleItemOffers": ["a", "b"],
        "SingleItemOffersRemainingDurationInSeconds": 3600,
        "SingleItemStoreOffers": [
            {"OfferID": "a", "Cost": {VP: 1275}, "Rewards": [{"ItemTypeID": "x", "ItemID": "a"}]},
            {"OfferID": "b", "Cost": {VP: 3550}, "Rewards": [{"ItemTypeID": "x", "ItemID": "b"}]},
        ],
    },
    "BonusStore": None,
}


def test_parse_storefront():
    items, remaining = parse_storefront(STOREFRONT)
    assert items == [("a", 1275), ("b", 3550)]
    assert remaining == 3600


def test_parse_storefront_old_format_and_empty():
    items, _ = parse_storefront({"SkinsPanelLayout": {"SingleItemOffers": ["a"]}})
    assert items == [("a", 0)]
    with pytest.raises(valorant.StoreError):
        parse_storefront({"SkinsPanelLayout": {}})


def test_shards():
    assert shard_for_region("BR1") == "na"
    assert shard_for_region("LA2") == "na"
    assert shard_for_region("EUW1") == "eu"
    assert shard_for_region("KR") == "kr"
    assert shard_for_region("SG2") == "ap"
    assert shard_for_region(None) is None
    assert shard_from_log("x https://pd.eu.a.pvp.net/a y https://pd.na.a.pvp.net/b") == "na"


def test_parse_lockfile():
    assert riotclient.parse_lockfile("Riot Client:123:51994:segredo:https") == (123, 51994, "segredo")
    assert riotclient.parse_lockfile("lixo") is None


def test_tokens_repr_hides_secrets():
    t = riotclient.Tokens("ACCESS-SECRET", "ENT-SECRET", "puuid-1234")
    assert "SECRET" not in repr(t)


@pytest.fixture
def watcher(tmp_path, monkeypatch):
    state = BridgeState()
    sent = []

    async def listener(msg):
        if msg["type"] == "valorantStore":
            sent.append(msg)

    state.subscribe(listener)
    w = ValorantWatcher(state, cache_path=tmp_path / "store.json", catalog=object())
    w.sent = sent
    w.calls = 0
    w.riot_open = True
    w.fail = False

    monkeypatch.setattr(riotclient, "find_credentials", lambda: riotclient.Credentials(1, "p") if w.riot_open else None)

    async def get_tokens(session, creds):
        return riotclient.Tokens("a", "e", "puuid")

    async def fetch_store(session, creds, tokens, catalog):
        w.calls += 1
        if w.fail:
            raise valorant.StoreError("HTTP 400")
        return {"account": valorant.account_id(tokens.puuid), "savedAt": "2026-12-11T20:00:00",
                "expiresAt": 1000.0 + 3600, "skins": [{"uuid": "a", "name": "Vandal", "priceVP": 1775, "image": ""}]}

    monkeypatch.setattr(riotclient, "get_tokens", get_tokens)
    monkeypatch.setattr(valorant, "fetch_store", fetch_store)
    return w


async def test_fetches_once_per_day_and_saves_cache(watcher):
    await watcher.check(now=1000)
    await watcher.check(now=1030)
    assert watcher.calls == 1  # a loja do dia não é buscada de novo
    assert watcher.sent[-1]["source"] == "live" and watcher.sent[-1]["skins"][0]["name"] == "Vandal"
    assert len(watcher.sent) == 1  # nada repetido para o celular
    assert json.loads(watcher.cache_path.read_text(encoding="utf-8"))["skins"]
    assert watcher.state.valorant is True


async def test_riot_closed_uses_cache_then_closed_after_reset(watcher):
    await watcher.check(now=1000)
    watcher.riot_open = False
    await watcher.check(now=2000)
    assert watcher.sent[-1]["source"] == "cache"
    await watcher.check(now=1000 + 3601)  # passou do reset
    assert watcher.sent[-1] == valorant.CLOSED
    assert watcher.state.valorant is False


async def test_cache_survives_restart(watcher, tmp_path):
    await watcher.check(now=1000)
    again = ValorantWatcher(BridgeState(), cache_path=watcher.cache_path, catalog=object())
    assert again.store and again.store["skins"][0]["name"] == "Vandal"


async def test_error_waits_before_retrying(watcher):
    watcher.fail = True
    await watcher.check(now=1000)
    assert watcher.sent[-1]["error"] == "HTTP 400"
    await watcher.check(now=1100)
    assert watcher.calls == 1  # espera 5 min antes de tentar de novo
    watcher.fail = False
    await watcher.check(now=1000 + ValorantWatcher.RETRY_SECONDS)
    assert watcher.calls == 2 and watcher.sent[-1]["source"] == "live"
