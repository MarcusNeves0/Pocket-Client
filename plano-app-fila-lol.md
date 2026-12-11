# App Riot no Celular (LoL + VALORANT): plano do projeto

## 1. Visão geral

App de celular que conversa com os jogos da Riot rodando no PC. Ao abrir, a pessoa escolhe **League of Legends** ou **VALORANT**.

**League of Legends**
1. **Fila**: mostra o tempo na fila e o tempo estimado.
2. **Partida encontrada**: mostra os botões **Aceitar** e **Recusar**, com o timer do ready check.
3. **Seleção de campeões**: mostra os campeões que cada jogador dos dois times vai escolhendo, os bans, o timer da fase e a vez de quem é.

**VALORANT**
4. **Loja do dia**: as 4 skins da loja diária, com imagem, preço em VP e um contador até a próxima troca. Mercado Noturno e bundles ficam para depois.

Pensado para ser usado por mim e compartilhado com amigos.

### Decisões já tomadas

| Tema | Decisão |
|---|---|
| Linguagem principal | **Python** |
| Arquitetura | **Ponte local no PC + página web (PWA) no celular**, na mesma rede Wi-Fi |
| Login | **Nenhum.** Usa a sessão já aberta do cliente do LoL e do Riot Client (via `lockfile`). Nunca pede a senha da conta Riot |
| Navegação | Tela inicial com a escolha **LoL / VALORANT**. O app lembra a última escolha. A tela de "partida encontrada" do LoL aparece por cima de qualquer tela |
| VALORANT | Só **leitura** da loja. Fase separada, depois do MVP do LoL, por ser a parte mais frágil |
| Distribuição | `.exe` gerado com **PyInstaller** |
| Atualizações | Interface baixada do GitHub ou Cloudflare Pages a cada abertura + atualizador automático do `.exe` pelas Releases do GitHub |
| Nuvem / relay | **Fora do escopo inicial.** Possível fase futura, para usar no 4G |

---

## 2. Arquitetura

```
┌──────────────────────── PC ────────────────────────┐
│                                                    │
│  Cliente do LoL ──(LCU API: HTTPS + WSS local)──┐  │
│  (127.0.0.1:porta do lockfile)                  │  │
│                                                 │  │
│  Riot Client ──(API local: tokens)──────────────┤  │
│  (lockfile próprio)                             │  │
│                                                 ▼  │
│                         Ponte Python (o .exe)      │
│                         - lcu-driver (LCU)         │
│                         - loja VALORANT ───────────┼──► pd.{shard}.a.pvp.net
│                                                    │    (servidor do VALORANT)
│                         - servidor HTTP + WS       │
│                         - serve a interface        │
│                         - mostra QR code           │
└─────────────────────────────┬──────────────────────┘
                              │ Wi-Fi local
                              │ http://IP-DO-PC:8765/?t=TOKEN
                              ▼
                    ┌──────────────────┐
                    │ Celular (PWA)    │
                    │ HTML/CSS/JS      │
                    └──────────────────┘

Interface (HTML/CSS/JS) ← baixada do GitHub/Cloudflare Pages pela ponte
Atualização do .exe     ← GitHub Releases
```

### Por que não hospedar a página direto na Cloudflare

Uma página em `https://` não pode abrir `ws://` sem criptografia para um IP da rede local: o navegador bloqueia por mixed content e pelas restrições de acesso à rede privada. Por isso, a **ponte baixa a interface e a serve localmente** (mesma origem, `http://`).

### Por que precisa de um programa no PC

A LCU (League Client Update API) só escuta em `127.0.0.1`. O celular não alcança essa API diretamente, e a API oficial da Riot na internet não tem fila, ready check nem seleção de campeões ao vivo.

---

## 3. Stack

### Ponte (Python 3.11+)

| Pacote | Uso |
|---|---|
| `lcu-driver` | Acha o lockfile, autentica e assina os eventos da LCU via WebSocket |
| `aiohttp` (ou FastAPI + uvicorn) | Servidor HTTP para a interface + WebSocket para o celular |
| `qrcode` (+ `pillow`) | QR code com a URL e o token de acesso |
| `httpx` ou `aiohttp.ClientSession` | Baixar a interface, o manifesto de versão e os dados dos campeões |
| `pyinstaller` | Gerar o `.exe` |
| (opcional) `pystray` | Ícone na bandeja do Windows |

Tudo é assíncrono (asyncio), porque o `lcu-driver` já é async.

### Interface do celular

- HTML + CSS + JS puro (vanilla). Sem build step, para manter a atualização simples.
- `manifest.json` + ícones, para "Adicionar à tela inicial".
- WebSocket nativo do navegador.
- (opcional) `navigator.vibrate()` quando a partida for encontrada.

---

## 4. LCU API: o que precisamos

> ⚠️ A LCU **não é oficial nem documentada**. Os endpoints abaixo são os conhecidos pela comunidade e devem ser **conferidos na prática** (por exemplo, com o Swagger/OpenAPI da comunidade ou logando os eventos). O novo cliente do LoL, previsto para 2027, pode mudar ou quebrar essa API.

### 4.1 Conexão

- **Lockfile** (Windows, instalação padrão): `C:\Riot Games\League of Legends\lockfile`
  - Formato: `nome:pid:porta:senha:protocolo`
- **Autenticação**: HTTP Basic com usuário `riot` e a senha do lockfile.
- **Certificado**: autoassinado da Riot. Desativar a verificação SSL **só** para `127.0.0.1`, ou usar o `riotgames.pem`.
- **WebSocket**: `wss://127.0.0.1:{porta}/`, protocolo WAMP.
  - Assinar tudo: `[5, "OnJsonApiEvent"]`
  - Ou por endpoint: `[5, "OnJsonApiEvent_lol-matchmaking_v1_ready-check"]`
- O `lcu-driver` cuida disso tudo. A ponte deve **esperar o cliente abrir** e **reconectar** se ele fechar ou reiniciar.

### 4.2 Fase geral (máquina de estados)

| Endpoint | Uso |
|---|---|
| `GET /lol-gameflow/v1/gameflow-phase` (+ evento) | Fase atual: `None`, `Lobby`, `Matchmaking`, `ReadyCheck`, `ChampSelect`, `InProgress`, `WaitingForStats`, `EndOfGame`... |

Esse é o **evento mestre**, que decide qual tela o celular mostra.

### 4.3 Fila

| Endpoint | Campos úteis |
|---|---|
| `GET /lol-matchmaking/v1/search` (+ evento) | `searchState`, `timeInQueue` (s), `estimatedQueueTime` (s), `readyCheck` |

O `timeInQueue` não chega a cada segundo. A interface conta localmente a partir do último valor recebido.

### 4.4 Ready check (aceitar partida)

| Endpoint | Uso |
|---|---|
| `GET /lol-matchmaking/v1/ready-check` (+ evento) | `state` (`InProgress`, `EveryoneReady`, `StrangerNotReady`...), `playerResponse` (`None`, `Accepted`, `Declined`), `timer` |
| `POST /lol-matchmaking/v1/ready-check/accept` | Aceitar |
| `POST /lol-matchmaking/v1/ready-check/decline` | Recusar |

### 4.5 Seleção de campeões

| Endpoint | Uso |
|---|---|
| `GET /lol-champ-select/v1/session` (+ evento) | Estado completo da seleção |

Campos importantes da sessão:

- `localPlayerCellId`: qual "célula" sou eu
- `myTeam[]`: `cellId`, `championId`, `championPickIntent` (hover), `assignedPosition`, `spell1Id`, `spell2Id`
- `theirTeam[]`: `cellId`, `championId` (só aparece depois que o jogador confirma)
- `actions[][]`: `actorCellId`, `championId`, `type` (`pick` / `ban`), `completed`, `isInProgress`
- `bans`: `myTeamBans`, `theirTeamBans`
- `timer`: `phase` (`BAN_PICK`, `FINALIZATION`, `PLANNING`...), `adjustedTimeLeftInPhase` (ms)

`championId = 0` significa que o jogador ainda não escolheu nada.

### 4.6 Extras (opcionais)

- `GET /lol-summoner/v1/current-summoner`: nome e ícone do jogador, para mostrar "Conectado como X".
- `POST /lol-lobby/v2/lobby/matchmaking/search` e `DELETE` do mesmo endpoint: entrar ou sair da fila pelo celular (fase futura).

---

## 5. Dados dos campeões (ID → nome e ícone)

- **Data Dragon (oficial)**:
  - Versões: `https://ddragon.leagueoflegends.com/api/versions.json` (usar a primeira)
  - Campeões: `https://ddragon.leagueoflegends.com/cdn/{versao}/data/pt_BR/champion.json`
    - O campo `key` é o `championId` numérico. O campo `id` é o nome usado nas imagens.
  - Ícone: `https://ddragon.leagueoflegends.com/cdn/{versao}/img/champion/{id}.png`
- **Alternativa (CommunityDragon)**, direto pelo ID numérico:
  `https://raw.communitydragon.org/latest/plugins/rcp-be-lol-game-data/global/default/v1/champion-icons/{championId}.png`
- A ponte baixa o mapa ID → nome uma vez por versão e guarda em cache. O celular carrega as imagens direto da CDN.

---

## 5.1 VALORANT: loja do dia

> ⚠️ **Totalmente não oficial.** A loja não existe em nenhuma API oficial da Riot. Vem de uma API interna dos servidores do VALORANT, mapeada pela comunidade. Endpoints, versões e headers mudam com certa frequência (vários sites de loja já quebraram por isso). Isolar tudo em `valorant.py` e conferir a documentação da comunidade (por exemplo, valapidocs.techchrism.me) antes de implementar.

### Fluxo (sem pedir senha)

1. **Lockfile do Riot Client** (não é o do LoL): `%LocalAppData%\Riot Games\Riot Client\Config\lockfile`
   - Mesmo formato: `nome:pid:porta:senha:protocolo`. Basic auth `riot:senha`, certificado autoassinado, só `127.0.0.1`.
2. **Tokens**: `GET https://127.0.0.1:{porta}/entitlements/v1/token`
   - Devolve `accessToken`, `token` (entitlements) e `subject` (PUUID).
3. **Região / shard**: descobrir pela API local do Riot Client (por exemplo, nos argumentos de inicialização do jogo ou na sessão) ou deixar o usuário escolher nas configurações. Brasil = região `br`, shard `na`.
4. **Versão do cliente**: o header `X-Riot-ClientVersion` é obrigatório. Ler de um log local do jogo ou da API comunitária `https://valorant-api.com/v1/version`.
5. **Loja**: endpoint de storefront em `https://pd.{shard}.a.pvp.net/store/...`
   - A versão atual do endpoint (v2/v3, GET/POST) precisa ser **confirmada na documentação da comunidade**, porque já mudou.
   - Headers: `Authorization: Bearer {accessToken}`, `X-Riot-Entitlements-JWT: {token}`, `X-Riot-ClientVersion`, `X-Riot-ClientPlatform` (blob base64 conhecido da comunidade).
   - Campos de interesse: a seção da loja diária (`SkinsPanelLayout` ou equivalente) com os IDs das skins e o tempo restante em segundos. Os preços vêm nas ofertas.
6. **Nomes e imagens**: `https://valorant-api.com/v1/weapons/skinlevels/{uuid}?language=pt-BR` (base comunitária, funciona como um "Data Dragon do VALORANT"). Guardar em cache.

### Regras

- **Só leitura.** Nada de comprar, mudar loadout ou mexer na conta.
- **Nunca pedir login ou senha da Riot.** Só os tokens da sessão local, que não saem do PC.
- **Cache diário**: salvar a última loja (skins + horário de expiração) em `%APPDATA%`. Com o Riot Client fechado, o app mostra a "loja de hoje (salva)" enquanto ela não expirar.
- Buscar a loja ao abrir a aba, e ao expirar o contador. Nada de ficar consultando sem parar.

---

## 6. Protocolo ponte ↔ celular

WebSocket em `ws://IP-DO-PC:8765/ws?t=TOKEN`. Mensagens em JSON.

### Ponte → celular

A ponte envia **estado já processado**, não o JSON cru da LCU.

```json
{ "type": "status", "lol": true, "valorant": true, "summoner": "Nome#BR1" }

{
  "type": "valorantStore",
  "source": "live",
  "expiresInSec": 41230,
  "skins": [
    { "uuid": "...", "name": "Vandal Prime", "priceVP": 1775, "image": "https://media.valorant-api.com/..." }
  ]
}

{ "type": "phase", "phase": "Matchmaking" }

{ "type": "queue", "timeInQueue": 87, "estimated": 120 }

{ "type": "readyCheck", "state": "InProgress", "response": "None", "timer": 7 }

{
  "type": "champSelect",
  "phase": "BAN_PICK",
  "timeLeftMs": 23000,
  "localCellId": 2,
  "myTeam":   [{ "cellId": 0, "championId": 157, "intentId": 0, "position": "middle", "isActing": false }],
  "theirTeam":[{ "cellId": 5, "championId": 0, "isActing": true }],
  "bans": { "mine": [55, 0, 0], "theirs": [238, 0, 0] }
}
```

Ao conectar, o celular recebe **um snapshot completo** do estado atual, para não abrir em tela vazia.

### Celular → ponte

```json
{ "type": "accept" }
{ "type": "decline" }
{ "type": "getValorantStore" }
{ "type": "ping" }
```

`source` em `valorantStore` pode ser `"live"` (acabou de buscar) ou `"cache"` (loja salva, Riot Client fechado).

---

## 7. Telas da interface

### 7.0 Navegação

Rotas por hash na página: `#/inicio`, `#/lol`, `#/valorant`.

- **Tela inicial (`#/inicio`)**: dois cartões grandes.
  - **League of Legends**: status "Cliente aberto" ou "Cliente fechado".
  - **VALORANT**: status "Loja disponível", "Loja de hoje salva" ou "Riot Client fechado".
- Tocou num cartão: vai para a rota do jogo. Botão de voltar no topo leva à tela inicial.
- **Lembrar a última escolha** (`localStorage`, com try/catch): ao abrir, vai direto para o último jogo usado. Pela tela inicial sempre dá para trocar.
- **Prioridade da partida encontrada**: se o LoL entrar em `ReadyCheck`, a tela de ACEITAR aparece **por cima de qualquer rota** (inclusive Valorant e inicial), com vibração. Depois de responder ou de o ready check terminar, volta para onde estava.

### 7.1 VALORANT (`#/valorant`)

- Grade com as **4 skins**: imagem, nome e preço em VP.
- **Contador** até a próxima loja (`hh:mm:ss`), calculado localmente a partir de `expiresInSec`.
- Selo "Salva às HH:MM" quando `source = "cache"`.
- Estados: carregando / Riot Client fechado sem cache / erro ("A Riot mudou algo; aguarde uma atualização").

### 7.2 League of Legends (`#/lol`)

1. **Conectando / aguardando o LoL**: o PC está ligado, mas o cliente está fechado.
2. **Ocioso / lobby**: "Conectado como X". Nada acontecendo.
3. **Na fila**: cronômetro grande (`mm:ss`) + tempo estimado.
4. **Partida encontrada**: tela cheia, botões **ACEITAR** (grande, verde) e **Recusar**, timer regressivo, vibração. Depois de responder, mostra "Aceito ✓, aguardando os outros".
5. **Seleção de campeões**:
   - Duas colunas (meu time / time inimigo) com ícone, nome e posição.
   - Hover (pick intent) do meu time em versão transparente.
   - Destaque em quem está escolhendo agora, e em mim.
   - Bans no topo, timer da fase.
6. **Em partida**: "Partida em andamento" (estado simples).

Requisitos gerais: mobile-first, tema escuro, botões grandes, reconexão automática do WebSocket com indicador visual de "desconectado".

---

## 8. Segurança

- **Token de acesso**: a ponte gera um token aleatório (`secrets.token_urlsafe`) e o coloca na URL do QR code. Requisições ou WebSocket sem o token correto são recusados. Isso impede que outra pessoa na mesma rede aceite ou recuse por você.
- O token pode ser fixo por instalação (salvo em config), para o atalho na tela inicial continuar funcionando.
- A ponte escuta só na rede local. **Nunca** expor na internet sem a camada da fase futura.
- A senha do lockfile nunca sai do PC e nunca vai para o celular.
- O celular só pode fazer o que está no protocolo (aceitar, recusar). Nada de repassar chamadas arbitrárias para a LCU.

---

## 9. Atualizações

### 9.1 Interface (atualiza todo mundo sem baixar nada)

- A pasta `web/` fica num repositório no GitHub (ou no Cloudflare Pages).
- Um `manifest` remoto `ui-version.json`:
  ```json
  { "version": "1.3.0", "minBridge": "1.0.0", "url": "https://.../web-1.3.0.zip", "sha256": "..." }
  ```
- Quando a ponte abre:
  1. Baixa o `ui-version.json`.
  2. Se a versão for mais nova **e** compatível (`minBridge`), baixa o zip, confere o sha256 e extrai para `%APPDATA%/LolFilaRemota/web/`.
  3. Sem internet ou com erro: usa a cópia em cache. Se não houver cache, usa a cópia **embutida no .exe**.

### 9.2 Ponte (.exe)

- Ao abrir, consulta `https://api.github.com/repos/{usuario}/{repo}/releases/latest`.
- Se houver uma versão maior que a atual, avisa ("Atualização disponível") e, ao confirmar, baixa o novo `.exe`, troca o arquivo (por um script auxiliar, já que um `.exe` em execução não pode se sobrescrever) e reinicia.
- Alternativa pronta: biblioteca `tufup`.

---

## 10. Experiência no PC

- Ao abrir: janela simples (ou bandeja) com **QR code**, a URL por extenso e o status ("LoL: conectado / aguardando").
- Detectar o IP local certo (o da interface com rota para a internet, por exemplo abrindo um socket UDP para 8.8.8.8 e lendo o IP de origem).
- Na primeira execução, o Windows pede permissão no firewall: orientar a marcar "Redes privadas".
- (Opcional) Iniciar junto com o Windows.

---

## 11. Estrutura sugerida do projeto

```
lol-fila-remota/
├── bridge/
│   ├── main.py            # inicialização: config, servidor, LCU, QR
│   ├── lcu.py             # conexão lcu-driver, assinaturas, ações (accept/decline)
│   ├── state.py           # estado atual + conversão LCU → protocolo próprio
│   ├── server.py          # aiohttp: arquivos estáticos + WebSocket + token
│   ├── champions.py       # Data Dragon: mapa ID → nome/ícone, cache
│   ├── riotclient.py      # lockfile do Riot Client + tokens (entitlements)
│   ├── valorant.py        # loja do dia: storefront + valorant-api.com + cache diário
│   ├── updater.py         # atualização da interface + checagem de releases
│   ├── netutils.py        # IP local, porta livre
│   ├── qr.py              # gerar e mostrar o QR
│   └── config.py          # token, porta, caminhos (%APPDATA%)
├── web/
│   ├── index.html
│   ├── app.js             # WebSocket, rotas (#/inicio, #/lol, #/valorant), overlay do ready check, contadores
│   ├── style.css
│   ├── manifest.json
│   └── icons/
├── mock/
│   └── fake_lcu.py        # simula fila → ready check → seleção sem o LoL
├── scripts/
│   └── build.bat          # PyInstaller
├── requirements.txt
└── README.md
```

---

## 12. Fases de desenvolvimento

1. **Fase 0: exploração**
   - Script que conecta na LCU e **loga todos os eventos** de fila, ready check e seleção de campeões.
   - Entrar numa fila de verdade e salvar exemplos reais dos JSONs (servem de fixtures para o modo mock).
2. **Fase 1: MVP local**
   - Ponte com estado + servidor + WebSocket + token.
   - Interface com as telas de fila, aceitar e seleção de campeões.
   - QR code no terminal ou numa janela.
3. **Fase 2: polimento**
   - Ícones e nomes dos campeões, hover, destaques, vibração, PWA instalável.
   - Reconexão robusta (cliente fechou e reabriu, celular perdeu o Wi-Fi).
4. **Fase 3: distribuição**
   - `.exe` com PyInstaller, interface embutida, config em `%APPDATA%`.
   - Atualização remota da interface + checagem de releases.
   - README para os amigos (baixar, abrir, permitir no firewall, escanear o QR).
5. **Fase 4: VALORANT**
   - Exploração: script que lê o lockfile do Riot Client, pega os tokens e grava a resposta real da loja (fixture).
   - `riotclient.py` + `valorant.py` + cache diário.
   - Tela inicial com a escolha LoL / VALORANT, lembrar a última escolha, overlay do ready check por cima de tudo.
   - Aba da loja na interface.
6. **Fase futura (opcional)**
   - Relay na Cloudflare (Worker + Durable Objects) para usar no 4G, com pareamento por código.
   - Entrar ou sair da fila pelo celular.
   - Notificação push quando a partida for encontrada.

---

## 13. Testes

- **Modo mock** (`--mock`): substitui a LCU por um simulador que roda o ciclo `Lobby → Matchmaking → ReadyCheck → ChampSelect` com os JSONs gravados na Fase 0. Isso permite desenvolver a interface sem abrir o LoL nem entrar em fila. O mock também serve uma loja falsa do VALORANT a partir da fixture.
- Testar a prioridade do overlay: disparar um ready check no mock com o celular na aba do VALORANT.
- Testes unitários da conversão `LCU JSON → mensagem do protocolo` (`state.py`) com as fixtures.
- Teste manual em celular Android e iPhone (Safari tem particularidades com PWA e vibração; o iOS não suporta `vibrate`).

---

## 14. Riscos e limitações

| Risco | Mitigação |
|---|---|
| A LCU não é oficial e pode mudar | Isolar tudo em `lcu.py`/`state.py`. Acompanhar a comunidade |
| Novo cliente do LoL (2027) | Pode exigir reescrever a camada da LCU. O resto do projeto continua igual |
| Time inimigo só aparece depois do pick confirmado | Limitação do jogo, não do app |
| Firewall / rede de visitante isolada | Orientação no README. A fase futura com relay resolve |
| Antivírus implicando com o `.exe` do PyInstaller | Publicar o código-fonte, assinar o binário se possível, instruções no README |
| Política da Riot | Só ler o estado do cliente + aceitar ou recusar (o mesmo que apps como Blitz e Porofessor fazem). **Não** automatizar picks nem nada dentro da partida |
| API da loja do VALORANT é interna e não oficial | Só leitura, sem pedir senha, isolada em `valorant.py`. Corrigir via atualização quando quebrar. A aba mostra um erro amigável em vez de travar o app |
| Endpoint/headers da loja mudam | Versão do cliente obtida dinamicamente. Conferir a documentação da comunidade a cada quebra |
| Loja só disponível com o Riot Client aberto | Cache diário: mostra a "loja de hoje (salva)" até expirar |

---

## 15. Checklist para começar no Claude Code

- [ ] Criar o repositório e a estrutura de pastas
- [ ] `requirements.txt`: `lcu-driver`, `aiohttp`, `qrcode[pil]`
- [ ] Fase 0: script de log dos eventos + gravar as fixtures
- [ ] `state.py` + testes com as fixtures
- [ ] `server.py` com token + WebSocket + arquivos estáticos
- [ ] `web/` com as 6 telas
- [ ] Modo mock
- [ ] Testar de ponta a ponta numa fila real
- [ ] Build com PyInstaller
- [ ] Atualizador (interface + releases)
- [ ] VALORANT: script de exploração (tokens do Riot Client + loja real gravada)
- [ ] `riotclient.py` + `valorant.py` + cache diário
- [ ] Tela inicial LoL / VALORANT + lembrar a escolha + overlay do ready check por cima de tudo
- [ ] Aba da loja na interface
