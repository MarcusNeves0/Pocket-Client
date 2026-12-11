# Pocket Client

Aceite partidas do LoL pelo celular. Um programa roda no PC, conversa com o cliente do
League of Legends e mostra uma página no celular, na mesma rede Wi-Fi.

O plano completo está em [plano-app-fila-lol.md](plano-app-fila-lol.md).

---

## Como usar (sem linha de comando)

Você recebe uma pasta com 3 arquivos:

| Arquivo | Para quê |
|---|---|
| `PocketClient.exe` | Uso normal |
| `PocketClient-Gravar.bat` | Igual ao normal, mas também grava os eventos do LoL (para testes) |
| `PocketClient-Simular.bat` | Simula uma fila sem precisar do LoL aberto (para testar o celular) |

1. **Abra o LoL** e faça login.
2. **Dê dois cliques em `PocketClient.exe`.**
   - Se aparecer "O Windows protegeu o computador", clique em **Mais informações → Executar assim mesmo**.
     Isso acontece porque o programa não tem assinatura digital paga.
   - Se o Windows perguntar sobre o firewall, marque **Redes privadas** e clique em **Permitir**.
3. Abre uma janela preta (deixe aberta) e uma **página no navegador com o QR code**.
   Ela também mostra se o LoL foi encontrado e quantos celulares estão conectados.
4. **No celular** (no mesmo Wi-Fi do PC), aponte a câmera para o QR e abra o link.
5. Pronto. Quando a partida for encontrada, aparece o botão **ACEITAR** no celular.

Para fechar, feche a janela preta.

**Dica:** no celular, use "Adicionar à tela inicial". O atalho continua funcionando nas próximas vezes,
desde que o programa esteja aberto no PC.

### Se o celular não abrir a página

- Confira se o celular está no **mesmo Wi-Fi** do PC (não no 4G, e não numa rede de visitantes).
- No Windows, a rede do PC precisa estar como **Privada**: Configurações → Rede e Internet → Wi-Fi
  (ou Ethernet) → clique na rede → Tipo de perfil de rede → **Privada**.
- Se apareceu "Acesso negado", escaneie o QR de novo (o link tem uma senha).

---

## Validando com o LoL (Fase 0)

1. Abra o LoL.
2. Dois cliques em **`PocketClient-Gravar.bat`** e escaneie o QR com o celular.
3. Jogue uma fila **Alternada (Draft)**, que tem bans e picks em ordem, e confira:

| Momento | O que conferir no celular |
|---|---|
| Cliente aberto | Cartão com "Cliente aberto" e "Conectado como Nome#TAG" |
| Na fila | O cronômetro anda e o tempo estimado aparece |
| Partida encontrada | O overlay aparece e vibra (Android). **O número regressivo bate com o do cliente?** |
| Aceitar | Aceite pelo celular. O cliente do PC deve marcar como aceito |
| Seleção | Bans no topo, destaque em quem está escolhendo, hover transparente do seu time, "(você)", timer igual ao do cliente |
| Em partida | "Partida em andamento" |
| Fechar e reabrir o cliente | O celular mostra "Aguardando o LoL" e depois reconecta sozinho |

4. Feche a janela preta. As gravações ficam em `%APPDATA%\PocketClient\recordings`
   (cole esse caminho na barra do Explorador de Arquivos). Elas têm o seu nome de invocador.

Recusar pelo celular também funciona, mas dá penalidade de fila.

---

## Para desenvolvedores

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
```

| Comando | O que faz |
|---|---|
| `.venv\Scripts\python -m bridge` | Ponte normal (precisa do LoL aberto) |
| `.venv\Scripts\python -m bridge --mock` | Simula fila → partida encontrada → seleção |
| `.venv\Scripts\python -m bridge --record` | Ponte + grava os eventos em `%APPDATA%\PocketClient\recordings` |
| `.venv\Scripts\python -m pytest` | Testes |
| `scripts\build.bat` | Gera `dist\` com o `.exe` e os dois `.bat` |
| `.venv\Scripts\python scripts\explore_lcu.py --all` | Loga **todos** os eventos da LCU, não só os usados |

Outras opções da ponte: `--port N`, `--no-qr`, `--open`/`--no-open` (painel do PC no navegador), `-v`.

O painel do PC fica em `http://127.0.0.1:8765/pc` e só responde para o próprio PC.

### Status

| Fase | Situação |
|---|---|
| 0. Exploração | Gravação pronta (`--record`); falta gravar uma fila real |
| 1. MVP local | Ponte + WebSocket + token + telas (fila, aceitar, seleção) + modo mock |
| 2. Polimento | Parcial: ícones/nomes, hover, vibração, reconexão |
| 3. Distribuição | `.exe` com PyInstaller pronto; atualizador ainda não |
| 4. VALORANT | Só a tela e uma loja falsa no mock |

### Estrutura

```
bridge/         ponte Python (python -m bridge)
  main.py       inicialização, QR, servidor
  lcu.py        conexão com a LCU (processo/lockfile, WebSocket WAMP, reconexão)
  state.py      estado + conversão LCU -> protocolo do celular
  server.py     aiohttp: interface estática + WebSocket, protegidos por token
  recorder.py   gravação dos eventos (--record)
  champions.py  nomes dos campeões (Data Dragon) com cache
  config.py     token, porta, %APPDATA%\PocketClient
web/            interface do celular (HTML/CSS/JS puro, sem build)
mock/           simulador da LCU + fixtures
scripts/        build.bat, explore_lcu.py, make_icon.py
tests/          testes de state.py
```

### Notas

- **Não usa `lcu-driver`** (diferente do plano): ele controla o próprio event loop, o que atrapalha
  rodar junto com o servidor aiohttp. A conexão com a LCU é feita direto em `lcu.py`.
- **Login**: nenhum. Usa a sessão aberta do cliente; a senha do lockfile nunca sai do PC.
- **Segurança**: sem o token (na URL do QR ou no cookie salvo), a página e o WebSocket respondem 403.
  O celular só pode aceitar ou recusar; nada é repassado para a LCU além disso.
- O campo `timer` do ready check é tratado como tempo decorrido (12 s no total). Conferir com uma
  gravação real.
- **Ícones dos jogos**: a ponte lê os `.ico` que o Riot Client guarda em
  `C:\ProgramData\Riot Games\Metadata` e serve em `/game-icon/lol.png` e `/game-icon/valorant.png`.
  Sem o jogo instalado, usa a reserva em `web/icons/games/<jogo>.png` (hoje só a do VALORANT);
  sem nenhuma das duas, o celular mostra um emblema genérico.
- `dist\` não vai para o git. Para distribuir, a ideia é publicar o `.exe` nas Releases do GitHub (Fase 3).

---

Pocket Client não é endossado pela Riot Games e não reflete as opiniões da Riot Games nem de
ninguém envolvido oficialmente na produção ou gestão das propriedades da Riot Games. Riot Games
e todas as propriedades associadas são marcas comerciais ou registradas da Riot Games, Inc.
