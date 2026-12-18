"""O ACEITAR do celular chega no endpoint certo do cliente do LoL (só esses dois)."""
from aiohttp import web

from bridge import lcu
from bridge.state import BridgeState


async def run_answer(action, status):
    """Roda accept/decline contra um "cliente do LoL" de mentira e devolve o que ele recebeu."""
    calls = []

    async def handler(request):
        calls.append((request.method, request.path, request.headers.get("Authorization", "")))
        return web.Response(status=status)

    app = web.Application()
    app.router.add_post("/lol-matchmaking/v1/ready-check/{action}", handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]

    client = lcu.LcuClient(BridgeState())
    client._session = client._new_session(lcu.Credentials(port, "senha"))
    client._creds = Http(port)  # o cliente real é https; o de teste é http
    try:
        await getattr(client, action)()
    finally:
        await client._session.close()
        await runner.cleanup()
    return calls


class Http:
    def __init__(self, port):
        self.base_url = f"http://127.0.0.1:{port}"


async def test_accept_posts_to_ready_check_accept(caplog):
    caplog.set_level("INFO")
    calls = await run_answer("accept", 204)
    assert [(m, p) for m, p, _ in calls] == [("POST", "/lol-matchmaking/v1/ready-check/accept")]
    assert calls[0][2].startswith("Basic ")  # com a senha do lockfile
    assert "aceita pelo celular (ok)" in caplog.text


async def test_decline_and_error_is_logged(caplog):
    calls = await run_answer("decline", 500)
    assert [(m, p) for m, p, _ in calls] == [("POST", "/lol-matchmaking/v1/ready-check/decline")]
    assert "HTTP 500" in caplog.text


async def test_accept_without_lol_does_not_crash(caplog):
    await lcu.LcuClient(BridgeState()).accept()
    assert "não está conectado" in caplog.text
