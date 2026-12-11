import json

from bridge.relay import RelayClient, ws_url
from bridge.state import BridgeState


class FakeLol:
    def __init__(self):
        self.calls = []

    async def accept(self):
        self.calls.append("accept")

    async def decline(self):
        self.calls.append("decline")


class FakeWs:
    closed = False

    def __init__(self):
        self.sent = []

    async def send_str(self, data):
        self.sent.append(data)


def test_ws_url_uses_wss_for_https():
    assert ws_url("https://x.workers.dev/", "a" * 32, "s") == f"wss://x.workers.dev/ws/bridge?pc={'a' * 32}&secret=s"
    assert ws_url("http://127.0.0.1:8787", "b" * 32, "s").startswith("ws://127.0.0.1:8787/ws/bridge?")


async def test_forwards_state_but_not_local_only_messages():
    st = BridgeState()
    relay = RelayClient(st, FakeLol(), "https://x", "a" * 32, "s" * 32)
    relay._ws = FakeWs()
    await st.handle_lcu_event("/lol-gameflow/v1/gameflow-phase", "Matchmaking")
    await st.set_relay({"type": "relay", "enabled": True})
    types = [json.loads(m)["type"] for m in relay._ws.sent]
    assert "phase" in types
    assert "relay" not in types  # o código e o status da nuvem ficam só no painel do PC


async def test_only_protocol_commands_reach_the_client():
    st = BridgeState()
    lol = FakeLol()
    relay = RelayClient(st, lol, "https://x", "a" * 32, "s" * 32)
    relay._ws = FakeWs()
    await relay._handle(json.dumps({"type": "accept"}))
    await relay._handle(json.dumps({"type": "decline"}))
    await relay._handle(json.dumps({"type": "anything", "uri": "/lol-login/v1/session"}))
    await relay._handle("pong")
    assert lol.calls == ["accept", "decline"]


async def test_pair_code_and_paired_flow():
    st = BridgeState()
    relay = RelayClient(st, FakeLol(), "https://x", "a" * 32, "s" * 32)
    relay._ws = FakeWs()
    relay.online = True
    await relay._handle(json.dumps({"type": "pairCode", "code": "K7P2XM", "expiresAt": 1_700_000_000_000}))
    assert st.relay["code"] == "K7P2XM" and st.relay["expiresAt"] == 1_700_000_000
    await relay._handle(json.dumps({"type": "paired"}))
    assert json.loads(relay._ws.sent[-1]) == {"type": "newPairCode"}  # código usado: pede outro
