from bridge import gameicons


def test_valorant_uses_bundled_fallback_when_not_installed(monkeypatch, tmp_path):
    monkeypatch.setattr(gameicons, "METADATA", tmp_path)  # nenhum jogo "instalado"
    gameicons._cache.clear()
    png = gameicons.icon_png("valorant")
    assert png and png[:8] == b"\x89PNG\r\n\x1a\n"
    assert gameicons.available()["valorant"] is True
    assert gameicons.icon_png("lol") is None  # LoL não tem reserva no repositório
    assert gameicons.icon_png("../config") is None
    gameicons._cache.clear()
