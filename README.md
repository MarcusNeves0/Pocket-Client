# Pocket Client

Aceite partidas do LoL pelo celular. Uma ponte em Python roda no PC, conversa com o cliente do
League of Legends (LCU) e serve uma página web (PWA) para o celular na mesma rede Wi-Fi.

O plano completo está em [plano-app-fila-lol.md](plano-app-fila-lol.md).

## Status

| Fase | Situação |
|---|---|
| 0. Exploração | `scripts/explore_lcu.py` pronto; falta gravar JSONs reais numa fila |
| 1. MVP local | Ponte + WebSocket + token + telas (fila, aceitar, seleção) + modo mock |
| 2. Polimento | Parcial: ícones/nomes, hover, vibração, reconexão |
| 3. Distribuição | `scripts/build.bat` inicial; atualizador ainda não |
| 4. VALORANT | Só a tela e uma loja falsa no mock |

## Rodando

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
```

Com o LoL aberto:

```powershell
.venv\Scripts\python -m bridge
```

Sem o LoL (simula fila → partida encontrada → seleção de campeões):

```powershell
.venv\Scripts\python -m bridge --mock
```

A ponte mostra um QR code e a URL `http://IP-DO-PC:8765/?t=TOKEN`. Abra no celular. Se o Windows
perguntar sobre o firewall, permita em **Redes privadas**.

Opções: `--port N`, `--no-qr`, `-v` (log detalhado).

## Testes

```powershell
.venv\Scripts\python -m pytest
```

## Estrutura

```
bridge/         ponte Python (python -m bridge)
  main.py       inicialização, QR, servidor
  lcu.py        conexão com a LCU (lockfile/processo, WebSocket WAMP, reconexão)
  state.py      estado + conversão LCU -> protocolo do celular
  server.py     aiohttp: interface estática + WebSocket, protegidos por token
  champions.py  nomes dos campeões (Data Dragon) com cache
  config.py     token, porta, %APPDATA%\PocketClient
web/            interface do celular (HTML/CSS/JS puro, sem build)
mock/           simulador da LCU + fixtures
scripts/        explore_lcu.py (Fase 0), build.bat (PyInstaller)
tests/          testes de state.py
```

## Notas

- **Não usa `lcu-driver`** (diferente do plano): ele controla o próprio event loop, o que atrapalha
  rodar junto com o servidor aiohttp. A conexão com a LCU é feita direto em `lcu.py` (~150 linhas).
- **Login**: nenhum. Usa a sessão aberta do cliente; a senha do lockfile nunca sai do PC.
- **Segurança**: sem o token (na URL do QR ou no cookie salvo), a página e o WebSocket respondem 403.
  O celular só pode aceitar ou recusar; nada é repassado para a LCU além disso.
- O campo `timer` do ready check é tratado como tempo decorrido (12 s no total). Conferir com uma
  gravação real da Fase 0.
