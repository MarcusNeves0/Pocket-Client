# Pocket Client

Aceite partidas do LoL e veja a loja do dia do VALORANT pelo celular. Um programa roda no PC, conversa com o cliente do
League of Legends e manda tudo para o celular pela internet (ou pela rede Wi-Fi, sem internet).

O plano completo está em [plano-app-fila-lol.md](plano-app-fila-lol.md).

**Site do celular:** https://pocket-client.marcusneves0.workers.dev

**⬇ Baixar o programa do PC (Windows):** https://pocket-client.marcusneves0.workers.dev/download

---

## Como usar (sem linha de comando)

**Baixe o `PocketClient.exe`** em https://pocket-client.marcusneves0.workers.dev/download (é só
ele; pode deixar em qualquer pasta). Quem gera pelo código (`scripts\build.bat`) recebe a pasta
completa:

| Arquivo | Para quê |
|---|---|
| `PocketClient.exe` | Uso normal |
| `PocketClient-Gravar.bat` | Igual ao normal, mas também grava os eventos do LoL (para testes) |
| `PocketClient-Simular.bat` | Simula uma fila sem precisar do LoL aberto (para testar o celular) |

### No PC
1. **Abra o LoL** e faça login.
2. **Dê dois cliques em `PocketClient.exe`.**
   - Se aparecer "O Windows protegeu o computador", clique em **Mais informações → Executar assim mesmo**.
     Isso acontece porque o programa não tem assinatura digital paga.
3. Abre uma janela preta (deixe aberta) e uma página no navegador com um **código de 6 caracteres**
   (ex.: `K7P2XM`) e um QR code.

### No celular (só na primeira vez)
4. Abra **https://pocket-client.marcusneves0.workers.dev** e digite o código. Ou aponte a câmera
   para o QR da página do PC, que já conecta sozinho.
5. **Instale o app:** no Android aparece o botão **Instalar o app** na tela inicial do site; no iPhone,
   toque em **Compartilhar → Adicionar à Tela de Início**.

**Loja do VALORANT:** basta o **Riot Client** aberto e logado no PC (não precisa abrir o jogo). A loja
fica salva e aparece no celular mesmo depois de fechar o Riot Client, até o reset do dia. Quando a
**loja noturna** estiver aberta, ela aparece embaixo, com as cartas para revelar, e fica salva até acabar.

**"Sua Loja" do LoL:** nas semanas do evento, aparece na aba do LoL com as ofertas, os descontos e as
cartas para revelar. Precisa do cliente do LoL aberto uma vez; depois fica salva ("salva às…") até o
evento acabar. Revelar no celular não vira as cartas no jogo.

Pronto. Das próximas vezes é só abrir o app: ele conecta sozinho quando o Pocket Client estiver aberto
no PC, **até no 4G**. Quando a partida for encontrada, aparece o botão **ACEITAR** (e o Android vibra).

Para fechar, feche a janela preta. O código troca sozinho a cada 10 minutos e só vale uma vez; os
celulares já conectados não precisam dele de novo. Na página do PC dá para **desconectar todos os
celulares** (eles vão precisar de um código novo).

### Sem internet (mesmo Wi-Fi)
Na página do PC, abra **"Conexão pela rede local"** e escaneie aquele QR. Funciona só no mesmo Wi-Fi.
Se o Windows perguntar sobre o firewall, marque **Redes privadas**. Se não abrir:
- confira se o celular está no **mesmo Wi-Fi** do PC (não numa rede de visitantes);
- a rede do PC precisa estar como **Privada**: Configurações → Rede e Internet → Wi-Fi (ou Ethernet)
  → clique na rede → Tipo de perfil de rede → **Privada**.

---

## Validando com o LoL (Fase 0)

1. Abra o LoL.
2. Dois cliques em **`PocketClient-Gravar.bat`** e conecte o celular pelo código.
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

Outras opções da ponte: `--port N`, `--no-qr`, `--open`/`--no-open` (painel do PC no navegador),
`--relay URL` (outra ponte na nuvem, ex.: `http://127.0.0.1:8787`), `--no-relay` (só rede local), `-v`.

O painel do PC fica em `http://127.0.0.1:8765/pc` e só responde para o próprio PC.

### "Sua Loja" do LoL (`bridge/lcu.py`)

- `GET /lol-yourshop/v1/status` (também por evento) diz se o evento está aberto (`hubEnabled`).
  Aberto: `GET /lol-yourshop/v1/offers`, de novo a cada 5 min (revelar no cliente não gera evento).
- Só leitura: o programa nunca chama `POST .../reveal` nem `.../purchase`.
- Fica salva em `%APPDATA%\PocketClient\lol-yourshop.json` até o fim do evento (ou até o cliente dizer
  que acabou), e aparece no celular com o LoL fechado.
- A primeira resposta real é gravada em `%APPDATA%\PocketClient\recordings\lol-yourshop-*.json`,
  para conferir o formato quando o evento abrir (o formato veio da documentação do próprio cliente,
  `/help`; ainda sem um evento real para testar).

### Loja do VALORANT (`bridge/valorant.py`)

⚠️ Não oficial: a loja vem de uma API interna dos servidores do VALORANT, mapeada pela comunidade
(valapidocs.techchrism.me). Pode quebrar quando a Riot mudar algo; aí o celular mostra "Loja indisponível".

- Tokens da conta logada: `GET https://127.0.0.1:{porta}/entitlements/v1/token` (lockfile do Riot Client).
- Região: `/riotclient/region-locale` (ex.: `BR1` → shard `na`), com o `ShooterGame.log` como reserva.
- Loja: `POST https://pd.{shard}.a.pvp.net/store/v3/storefront/{puuid}` (loja do dia + `BonusStore`, a
  loja noturna); nomes e imagens em pt-BR pelo
  `valorant-api.com` (cache em `%APPDATA%\PocketClient\valorant-skins-pt-BR.json`).
- Busca uma vez por dia (e de novo no reset); depois de erro espera 5 min. A loja fica em
  `%APPDATA%\PocketClient\valorant-store.json`.
- Os tokens nunca saem do PC: para o celular e a nuvem vão só nomes, preços e imagens.

### Ponte na Cloudflare (`cloud/`)

O site do celular e a ponte PC ↔ celular rodam num Worker da Cloudflare com dois Durable Objects:
`Room` (um por PC: liga o PC aos celulares e guarda o último estado) e `Directory` (códigos de
pareamento de 6 caracteres, 10 min, uso único, com limite de tentativas por IP). O site é a própria
pasta `web/` (o que não deve ir para lá fica em `web/.assetsignore`).

- **Publicação:** automática a cada push na `main` (Workers Builds, diretório raiz `cloud`). Antes do
  deploy, `cloud/build.mjs` monta `cloud/public` com a pasta `web/` + o download do PC.
- **Download do PC:** `/download` entrega `cloud/downloads/PocketClient.exe`. Ele fica fora de `web/`
  porque o próprio `.exe` embute a pasta `web/`. **Para publicar uma versão nova:** rode
  `scripts\build.bat`, copie `dist\PocketClient.exe` para `cloud\downloads\` e faça o push.
- **Testar localmente:** `cd cloud`, `npm install`, `npx wrangler dev --port 8787` e, em outro terminal,
  `.venv\Scripts\python -m bridge --mock --relay http://127.0.0.1:8787`. Abra `http://127.0.0.1:8787`.
- **Endereço:** `DEFAULT_RELAY_URL` em `bridge/config.py` (cada PC pode sobrescrever com `relay_url`
  no `%APPDATA%\PocketClient\config.json`).
- **Segurança:** o PC só faz conexão de saída e se identifica com `pc_id` + `pc_secret` (gerados na
  primeira execução). Cada celular pareado recebe uma chave própria. Do celular para o PC só passam
  aceitar e recusar. As mensagens (fila, seleção, nome do invocador) passam pela Cloudflare; a senha do
  lockfile nunca sai do PC.

### Status

| Fase | Situação |
|---|---|
| 0. Exploração | Gravação pronta (`--record`); falta gravar uma fila real |
| 1. MVP local | Ponte + WebSocket + token + telas (fila, aceitar, seleção) + modo mock |
| 2. Polimento | Parcial: ícones/nomes, hover, vibração, reconexão |
| 3. Distribuição | `.exe` com PyInstaller pronto; atualizador ainda não |
| Futura (adiantada) | Ponte na Cloudflare: código de pareamento, app instalável, funciona no 4G |
| 4. VALORANT | Loja do dia e loja noturna reais (só leitura), com cache diário |
| Extra | "Sua Loja" do LoL (só leitura), aparece sozinha quando o evento abre |

### Estrutura

```
bridge/         ponte Python (python -m bridge)
  main.py       inicialização, QR, servidor
  lcu.py        conexão com a LCU (processo/lockfile, WebSocket WAMP, reconexão)
  state.py      estado + conversão LCU -> protocolo do celular
  server.py     aiohttp: interface estática + WebSocket, protegidos por token
  recorder.py   gravação dos eventos (--record)
  relay.py      conexão com a ponte na Cloudflare (código de pareamento)
  riotclient.py lockfile do Riot Client + tokens da sessão (só 127.0.0.1)
  valorant.py   loja do dia do VALORANT: storefront + valorant-api.com + cache
  gameicons.py  ícones dos jogos (instalação local ou web/icons/games)
  champions.py  nomes dos campeões (Data Dragon) com cache
  config.py     token, porta, %APPDATA%\PocketClient
web/            interface do celular (HTML/CSS/JS puro, sem build) = site da Cloudflare
cloud/          Worker da Cloudflare (ponte PC <-> celular, pareamento, download do .exe)
mock/           simulador da LCU + fixtures
scripts/        build.bat, explore_lcu.py, make_icon.py
tests/          testes (estado, nuvem, loja do VALORANT, ícones)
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
