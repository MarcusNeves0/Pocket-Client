import json
from pathlib import Path

from bridge import lcu
from bridge.state import LOL_SHOP_CLOSED, BridgeState, convert_lol_shop

FIXTURE = json.loads((Path(__file__).parent.parent / "mock/fixtures/lol_yourshop.json").read_text(encoding="utf-8"))
DISABLED = {"endTime": "2030-01-01T09:00:00Z", "hubEnabled": False, "name": "YS Deactivated",
            "startTime": "2020-01-01T09:00:00Z"}  # resposta real com o evento fechado


def test_closed_when_disabled_or_empty():
    assert convert_lol_shop(DISABLED, None) == LOL_SHOP_CLOSED
    assert convert_lol_shop(FIXTURE["status"], []) == LOL_SHOP_CLOSED
    assert convert_lol_shop(None, FIXTURE["offers"]) == LOL_SHOP_CLOSED


def test_converts_offers():
    msg = convert_lol_shop(FIXTURE["status"], FIXTURE["offers"])
    assert msg["active"] and msg["name"] == "Sua Loja (teste)"
    assert msg["endsAt"] == 1799172000000
    first = msg["offers"][0]
    assert first == {"id": "mock-ys-1", "skinName": "Ahri Dinastia", "championId": 103, "skinId": 103001,
                     "originalPrice": 1350, "price": 540, "discount": 60, "owned": False, "revealed": True,
                     "expiresAt": 1799172000000}
    assert msg["offers"][5]["discount"] == 0  # sem preço revelado: sem desconto inventado


class FakeLcu(lcu.LcuClient):
    def __init__(self, state, responses):
        super().__init__(state)
        self.responses = responses
        self.calls = []

    async def request(self, method, uri):
        self.calls.append((method, uri))
        return self.responses.get(uri)


async def test_refresh_only_reads(tmp_path, monkeypatch):
    monkeypatch.setattr(lcu, "app_dir", lambda: tmp_path)
    st = BridgeState()
    client = FakeLcu(st, {"/lol-yourshop/v1/offers": FIXTURE["offers"]})
    await client._refresh_shop(FIXTURE["status"])
    assert st.lol_shop["active"] and len(st.lol_shop["offers"]) == 6
    assert all(method == "GET" for method, _ in client.calls)  # nunca revela nem compra
    assert list((tmp_path / "recordings").glob("lol-yourshop-*.json"))  # primeira resposta gravada

    await client._refresh_shop(DISABLED)
    assert st.lol_shop == LOL_SHOP_CLOSED


async def test_lol_closed_keeps_shop_as_saved():
    st = BridgeState()
    st.lol = True
    await st.set_lol_shop({**convert_lol_shop(FIXTURE["status"], FIXTURE["offers"]), "source": "live"})
    await st.set_lol_connected(False)
    assert st.lol_shop["active"] and st.lol_shop["source"] == "cache"


async def test_shop_cache_survives_restart_until_event_ends(tmp_path, monkeypatch):
    monkeypatch.setattr(lcu, "app_dir", lambda: tmp_path)
    st = BridgeState()
    client = FakeLcu(st, {"/lol-yourshop/v1/offers": FIXTURE["offers"]})
    await client._refresh_shop(FIXTURE["status"])
    assert st.lol_shop["source"] == "live" and st.lol_shop["savedAt"]

    saved = lcu.load_shop_cache(now_ms=1_700_000_000_000)
    assert saved["source"] == "cache" and len(saved["offers"]) == 6
    assert lcu.load_shop_cache(now_ms=1799172000000 + 1) is None  # evento acabou

    fresh = BridgeState()
    await FakeLcu(fresh, {})._refresh_shop(None)  # cliente sem resposta: não apaga nada
    assert lcu.shop_cache_path().exists()

    await client._refresh_shop(DISABLED)  # o cliente diz que acabou: apaga
    assert not lcu.shop_cache_path().exists() and st.lol_shop == LOL_SHOP_CLOSED


async def test_unchanged_offers_are_not_resent(tmp_path, monkeypatch):
    monkeypatch.setattr(lcu, "app_dir", lambda: tmp_path)
    st = BridgeState()
    sent = []

    async def listener(msg):
        if msg["type"] == "lolShop":
            sent.append(msg)

    st.subscribe(listener)
    client = FakeLcu(st, {"/lol-yourshop/v1/offers": FIXTURE["offers"]})
    await client._refresh_shop(FIXTURE["status"])
    await client._refresh_shop(FIXTURE["status"])
    assert len(sent) == 1
