# GuildBox offline nativo e provedores independentes (spec 0010 — candidata)

Status: implementação B integrada à branch de desenvolvimento em 09/12/2026,
com correções R1 verificadas em testes focais. Homologação offline integral
pós-R1 e segurança do lifecycle pendentes na R2. O roteiro abaixo descreve o
bootstrap existente, não constitui autorização de operação em host compartilhado.

## 1. Configuração por função (D01/D02)

Quatro funções escolhem provedor de forma independente, sempre no servidor:

| Função | Seletor | URL / modelo / chave |
|---|---|---|
| Chat principal (engine/Playground) | `AI_PROVIDER` | Ollama: `OLLAMA_BASE_URL`, `OLLAMA_CHAT_MODEL`, `OLLAMA_API_KEY` · OpenAI-compatible: `OPENAI_COMPATIBLE_BASE_URL`, `OPENAI_COMPATIBLE_CHAT_MODEL`, `OPENAI_COMPATIBLE_API_KEY` |
| Planner (roteador) | `AGENT_ROUTER_PROVIDER` | `AGENT_ROUTER_BASE_URL`, `AGENT_ROUTER_MODEL`, `AGENT_ROUTER_API_KEY` |
| Scheduling Agent V2 | `SCHEDULING_AGENT_V2_PROVIDER` | `SCHEDULING_AGENT_V2_BASE_URL`, `SCHEDULING_AGENT_V2_MODEL`, `SCHEDULING_AGENT_V2_API_KEY` |
| Embeddings | `EMBEDDING_PROVIDER` (default `ollama`) | Ollama: `OLLAMA_EMBEDDING_BASE_URL`, `OLLAMA_EMBEDDING_MODEL`, `OLLAMA_EMBEDDING_API_KEY` · OpenAI-compatible: `OPENAI_COMPATIBLE_EMBEDDING_BASE_URL/_MODEL/_API_KEY` |

Valores aceitos nos seletores: `ollama`, `openai_compatible`. Outros valores falham
na construção do provedor (erro tipado, sem fallback automático entre fornecedores).

### Precedência de URL e chave (router, agenda e embeddings OpenAI-compatible)

1. URL própria vazia → herda a URL padrão do provedor escolhido (`OLLAMA_*` ou
   `OPENAI_COMPATIBLE_*`); a chave própria, se preenchida, tem precedência.
   Sem chave própria, herda a chave padrão.
2. URL própria igual à padrão e chave própria vazia → herda a chave (mesmo endpoint).
3. URL própria diferente → usa **somente** a chave própria; vazia = sem `Authorization`.
   Mudança deliberada: antes a chave Cloud era herdada por qualquer host.
4. Embeddings Ollama nunca herdam a chave do chat (já era assim; agora a factory
   também não depende do provedor de chat).

### Política de endpoint (`app/core/network_policy.py`)

- Só `http`/`https`, com host; URL com usuário/senha, query ou fragmento é recusada.
- Loopback (`localhost`, 127.0.0.0/8, `::1`) **nunca** recebe chave: configuração com
  chave + loopback falha (evita mandar a chave Cloud ao Ollama local).
- Hosts sabidamente autenticados (`ollama.com`, `api.openai.com`) exigem chave.
- Sem chave, nenhum header `Authorization` (Ollama local, `http://ollama:11434` do Compose).
- Clientes HTTP com `trust_env=False` (proxies do ambiente ignorados) e sem seguir redirects.
- Mensagens de erro citam nomes de variáveis, nunca valores; `repr` dos provedores não
  contém credenciais.
- Chaves para endpoints remotos exigem `https`. HTTP sem autenticação continua
  permitido para servidores internos configurados, inclusive o Ollama do Compose.

### Capacidades OpenAI-compatible (P1)

Só o protocolo (`/chat/completions`, `/embeddings`) é implementado. O operador declara:
`OPENAI_COMPATIBLE_SUPPORTS_TOOLS` (false → `AIProviderToolsUnsupportedError` sem request,
o runtime cai no modo `llm`) e `OPENAI_COMPATIBLE_STRUCTURED_OUTPUT` (`json_schema` ou
`json_object` + instrução com o schema). Nenhum fornecedor real foi validado.

## 2. Perfil offline (D05)

`NETWORK_PROFILE=offline` valida as Settings na carga e recusa: URLs de IA não loopback
(inclusive router/agenda/OpenAI-compatible quando definidas), `DATABASE_URL` fora de
socket Unix/loopback, `REDIS_URL` externo, `UPSTASH_REDIS_URL`, `S3_ENDPOINT_URL`,
`DOCUMENT_STORAGE_BACKEND≠local`, `CHANNEL_DELIVERY_MODE` diferente de
`disabled`/`simulated`, `ZERNIO_SEND_ENABLED`, `ZERNIO_API_KEY` e `RESEND_API_KEY`.
Os defaults Cloud (`OLLAMA_BASE_URL=https://ollama.com`) falham fechados no perfil. Os
provedores construídos no perfil também recusam destino não loopback (defesa em profundidade).
O perfil não altera firewall nem políticas do host: o isolamento de execução vem do
namespace de rede do script abaixo.

## 3. Bootstrap nativo (D07)

Requisitos: Linux x86_64 (glibc 2.39 testada), Python ≥ 3.12, Node ^20.19 ou ≥ 22.12,
PostgreSQL 16 com `vector`, `pg_trgm`, `btree_gist`, Redis ≥ 7, Ollama ≥ 0.18,
util-linux (`unshare` sem privilégio). Medido: 8 CPUs, ~3,6 GB de RAM para os dois
modelos carregados, ~2,6 GB de disco para pesos, ~40 MB de wheels, ~32 MB de cache npm.

**Preparação e segurança:** use checkout limpo e máquina/VM dedicada, com diretório
novo e privado para o laboratório (fora do repositório, sem espaços no caminho).
O controle de PID/namespace do bootstrap ainda precisa da revisão R2. Não reutilize
PID files nem execute `start`, `stop` ou `netns-down` em host compartilhado enquanto
isso estiver pendente. Se o isolamento não for autorizado pelo ambiente, registre a
limitação; não desative a verificação nem altere o firewall do host.

O provisionamento de binários do sistema não é feito pelo script. A fase `prepare`
requer conectividade (ou fontes locais previamente provisionadas), e gera os wheels
fixados em `$GB_LAB/prep/wheelhouse`, seu manifesto SHA-256 e o cache npm em
`$GB_LAB/prep/npm-cache`. Os modelos não são baixados automaticamente: disponibilize
os manifests e blobs íntegros em `$GB_LAB/ollama-models` ou indique um store dedicado
com `GB_OLLAMA_MODELS`. Verifique a compatibilidade dos artefatos com a máquina,
licenças e espaço disponível. Os diretórios podem ser informados por `GB_WHEELHOUSE`,
`GB_WHEELHOUSE_SHA256` e `GB_NPM_CACHE`. Não distribua pesos ou dependências sem
verificar permissões. Se o destino não tiver internet, prepare os artefatos antes
em ambiente autorizado.

```bash
export GB_LAB=/caminho/fora/do/repo   # GB_WHEELHOUSE, GB_NPM_CACHE, GB_OLLAMA_MODELS opcionais
scripts/offline/guildbox-offline.sh prepare     # FASE CONECTADA (separada): wheels + cache npm
# copiar os modelos Ollama (llama3.2:3b, embeddinggemma) para $GB_LAB/ollama-models
scripts/offline/guildbox-offline.sh check       # falha listando o que falta
scripts/offline/guildbox-offline.sh netns-up    # namespace sem egress (só loopback)
scripts/offline/guildbox-offline.sh install     # venv nova (pip --no-index) + npm ci --offline
scripts/offline/guildbox-offline.sh init        # PG descartável, offline.env sintético, migrations
scripts/offline/guildbox-offline.sh start       # PG, Redis, Ollama, API, worker, frontend
scripts/offline/guildbox-offline.sh health      # readiness; código ≠ 0 se algo falhar
scripts/offline/guildbox-offline.sh stop && scripts/offline/guildbox-offline.sh netns-down
```

Endereços (somente dentro do netns): API `http://127.0.0.1:8000`, Web
`http://localhost:5173`, Ollama `127.0.0.1:11434`, PG/Redis por socket Unix em `$GB_LAB`.
O navegador deve executar no mesmo namespace; o host/LAN não acessa as portas.
Para smoke HTTP, depois de `health`, use `scripts/offline/guildbox-offline.sh run curl -fsS http://127.0.0.1:8000/health`.
Para a jornada automatizada, em base exclusivamente descartável, com Chrome/Chromium
previamente instalado:

```bash
scripts/offline/guildbox-offline.sh run python ../scripts/offline/e2e_journey.py \
  --out "$GB_LAB/e2e" --chrome /usr/bin/google-chrome
```

Ajuste o caminho do navegador à instalação local. Esse script cria dados sintéticos,
exercita o Playground e tenta a agenda; inspecione os registros persistidos e não
interprete a mera execução como sucesso da reserva. A versão pós-R1 ainda não foi
homologada por E2E. Não execute em banco de desenvolvimento existente.

Testes de contrato usam endpoints fictícios e mocks, não o perfil de configuração
runtime offline. Para a suíte dentro do namespace isolado, com bases separadas e
migrations aplicadas, use `scripts/offline/guildbox-offline.sh run env NETWORK_PROFILE=default python -m pytest -q`.
A alteração do perfil é exclusiva do processo de testes (que fixa endpoints fake);
o namespace continua isolado. Nunca desative o isolamento de rede para executar a suíte.
Locks: `backend/requirements-offline.lock.txt` (54 wheels binárias) e
`backend/build-requirements-offline.lock.txt`. O pacote do backend não é instalado: o
código roda a partir de `backend/` com `PYTHONPATH` explícito.

## 4. Embeddings, identidade e reindexação (D06)

- Modelo validado: `embeddinggemma` (768 dimensões, igual ao default e às colunas
  `Vector(768)`). Nenhuma migration é necessária.
- Identidade gravada em `embedding_model`: provedor + hash do endpoint, nome do
  modelo, dimensão e revisão. Configure `EMBEDDING_SPACE_REVISION` com a revisão ou
  digest dos pesos; mude-a se os pesos mudarem sem mudar a tag. Modelos/servidores
  distintos não compartilham índices. A mudança de endpoint pode exigir reindexação.
- Índices legados (nome Ollama sem hash) ficam fora da busca semântica por padrão.
  `EMBEDDING_LEGACY_SPACE=true` é compatibilidade **explícita**, somente para Ollama
  sem revisão, após confirmar a identidade dos pesos históricos. Não habilitar para
  evitar reindexação sem essa confirmação. Reindexe antes de ativar em produção.
- Reindexação de documento substitui chunks e metadados atomicamente; falha de
  atualização preserva o índice anterior e registra erro. O filtro de identidade
  impede usar o índice anterior caso o espaço configurado seja diferente.
- Buscas semânticas (estruturado, documentos, catálogo) filtram por identidade **e**
  dimensão: vetores de outro modelo nunca são comparados, mesmo com dimensão igual. A
  busca lexical continua; a semântica volta após reindexar.
- Trocar o modelo: ajuste a configuração e reindexe — conhecimento estruturado por
  `POST /api/v1/knowledge/bases/{id}/structured-index` (worker) ou
  `scripts/index_structured_knowledge.py`; documentos por
  `POST /api/v1/knowledge/documents/{id}/index`. Fazer primeiro em base descartável.
  Modelo com outra dimensão exige migration das colunas e não é suportado por esta entrega.

## 5. Limites conhecidos

- A prova original foi realizada no host Linux com os binários de sistema já
  instalados; instalação completa em outro SO limpo e novo E2E após R1 pendentes.
- `llama3.2:3b` em CPU não tem paridade com `gpt-oss:120b`; ver Handoff para qualidade e
  latência medidas contra as metas da spec 0008.
- Instagram/Zernio e Resend reais dependem de rede; no perfil offline o canal é
  simulado e o e-mail vai para o console.
- pgvector nativo do Ubuntu 24.04 é 0.6.0; o teste que fixa 0.8.4 (imagem Docker) falha
  nesse ambiente (falha preexistente de ambiente, não alterada).

## 6. LAB manual no host

Alternativa para testar pelo navegador do notebook, sem Docker e sem alterar
serviços existentes. Utiliza o perfil offline, Ollama CPU e sockets privados,
mas **não é uma prova de isolamento de rede do sistema operacional**. O fluxo
foi executado no LAB R1 em 09/12/2026; a retomada abaixo é documentada a partir
dos comandos utilizados, sem nova execução nesta atualização.

### Pré-condições

O laboratório deve estar provisionado em diretório privado, com uma cópia
independente do código em `src/` (sem .env reais), venv em `venv/`, dependências
npm e build do frontend apontando para `http://127.0.0.1:8017/api/v1`,
`offline.env` sintético, diretórios privados
`pgsock/`, `redis/`, `home/`, `storage/`, `ollama-home/` e store dedicado
`ollama-models/`. O launcher do repositório `scripts/offline/run_native.py` lê o env via
python-dotenv, limpa o ambiente, define PYTHONPATH e executa Python a
partir do backend do checkout/snapshot indicado. Não copie um env real ou reutilize o banco
de outra instalação. Para instalação nova e portátil use a seção 3 em
máquina/VM dedicada; este procedimento é para o LAB manual já provisionado.

O arquivo offline.env deve usar as configurações do exemplo offline, com
`FRONTEND_URL=http://127.0.0.1:5187`, CORS para esse endereço e
`http://localhost:5187`, URLs Ollama em `http://127.0.0.1:11437`, chaves de IA
vazias, DATABASE_URL e DATABASE_URL_TEST distintos, socket PG em
`$LAB/pgsock` e porta 55487, Redis em `$LAB/redis/redis.sock`, storage local,
segredos sintéticos e entrega simulada. Use a revisão/digest dos pesos em
EMBEDDING_SPACE_REVISION e mantenha EMBEDDING_LEGACY_SPACE=false. Não exponha
o conteúdo do env no terminal, nos logs ou no Git.

### Primeira partida ou retomada (systemd do usuário)

Os exemplos usam o diretório convencional do LAB preparado. Ajuste LAB
somente para o seu próprio laboratório; os nomes das unidades e portas
abaixo são exclusivos do LAB R1. Não executar como root.

```bash
export LAB="$HOME/.local/share/guildbox/lab-manual-r1"
export PG=/usr/lib/postgresql/16/bin
export NODE_BIN_DIR="$(dirname "$(command -v node)")"
# A partir da raiz do repositório que contém scripts/offline/run_native.py:
export GB_ROOT="$(pwd)"
export GB_SOURCE_ROOT="$LAB/src"
systemctl --user list-units 'guildbox-manual-r1-*' --all
ss -ltnH | awk '$4 ~ /:(8017|5187|11437|55487)$/ {print $4}'
test -x "$LAB/venv/bin/python" &&
  test -f "$GB_ROOT/scripts/offline/run_native.py" &&
  test -f "$LAB/offline.env" &&
  test -s "$LAB/src/frontend/dist/index.html"
```

Antes de prosseguir: os testes devem passar, nenhuma porta acima pode estar
ocupada e as unidades não devem estar ativas. Se estiverem ativas, verifique
status em vez de duplicar a partida. Se houver conflito ou estado ambíguo,
pare e investigue; nunca encerre um processo alheio para liberar a porta.
Confirme espaço, permissões privadas dos sockets, ausência de outro cluster
usando o diretório e disponibilidade dos dois modelos.

Na primeira partida somente, crie o cluster. Na retomada preserve pgdata.
O socket é privado; autenticação trust se restringe ao LAB descartável.

```bash
test -f "$LAB/pgdata/PG_VERSION" || \
  "$PG/initdb" -D "$LAB/pgdata" -U guildbox -A trust -E UTF8 --locale=C.UTF-8
```

Ative PostgreSQL, sem listener TCP:

```bash
systemd-run --user --unit=guildbox-manual-r1-pg \
  --property=WorkingDirectory="$LAB" --property=KillSignal=SIGINT \
  --property=TimeoutStopSec=60s \
  /usr/bin/env -i PATH=/usr/bin:/bin HOME="$LAB/home" LANG=C.UTF-8 \
  "$PG/postgres" -D "$LAB/pgdata" -h '' -k "$LAB/pgsock" \
  -p 55487 -c unix_socket_permissions=0700
"$PG/pg_isready" -h "$LAB/pgsock" -p 55487 -U guildbox
```

Prossiga apenas quando o banco aceitar conexões. Crie as bases somente
se ainda não existirem, e aplique as migrations antes de iniciar a API:

```bash
for db in guildbox guildbox_test; do
  "$PG/psql" -h "$LAB/pgsock" -p 55487 -U guildbox -d postgres -Atc \
    "select 1 from pg_database where datname='$db'" | grep -qx 1 || \
    "$PG/createdb" -h "$LAB/pgsock" -p 55487 -U guildbox "$db"
done
"$LAB/venv/bin/python" "$GB_ROOT/scripts/offline/run_native.py" --lab "$LAB" --source "$GB_SOURCE_ROOT" -- -m alembic upgrade head
"$LAB/venv/bin/python" "$GB_ROOT/scripts/offline/run_native.py" --lab "$LAB" --source "$GB_SOURCE_ROOT" -- -c 'import os; os.environ["DATABASE_URL"]=os.environ["DATABASE_URL_TEST"]; from alembic import command; from alembic.config import Config; command.upgrade(Config("alembic.ini"),"head")'
```

Ative Redis e Ollama próprios, sem utilizar o Redis ou Ollama global:

```bash
systemd-run --user --unit=guildbox-manual-r1-redis \
  --property=WorkingDirectory="$LAB" \
  /usr/bin/env -i PATH=/usr/bin:/bin HOME="$LAB/home" \
  /usr/bin/redis-server --port 0 --unixsocket "$LAB/redis/redis.sock" \
  --unixsocketperm 700 --save '' --appendonly no --dir "$LAB/redis" --daemonize no

systemd-run --user --unit=guildbox-manual-r1-ollama \
  --property=WorkingDirectory="$LAB" \
  /usr/bin/env -i PATH=/usr/local/bin:/usr/bin:/bin HOME="$LAB/ollama-home" \
  OLLAMA_HOST=127.0.0.1:11437 OLLAMA_MODELS="$LAB/ollama-models" \
  OLLAMA_NO_CLOUD=1 OLLAMA_NOPRUNE=1 OLLAMA_NUM_PARALLEL=1 \
  OLLAMA_MAX_LOADED_MODELS=2 CUDA_VISIBLE_DEVICES=-1 \
  HIP_VISIBLE_DEVICES=-1 ROCR_VISIBLE_DEVICES=-1 /usr/local/bin/ollama serve

redis-cli -s "$LAB/redis/redis.sock" ping
curl --noproxy '*' -fsS http://127.0.0.1:11437/api/tags
```

Confirme PONG e os modelos llama3.2:3b e embeddinggemma:latest. Depois:

```bash
systemd-run --user --unit=guildbox-manual-r1-api \
  --property=WorkingDirectory="$LAB" \
  "$LAB/venv/bin/python" "$GB_ROOT/scripts/offline/run_native.py" --lab "$LAB" --source "$GB_SOURCE_ROOT" -- -m uvicorn app.main:app \
  --host 127.0.0.1 --port 8017

systemd-run --user --unit=guildbox-manual-r1-worker \
  --property=WorkingDirectory="$LAB" \
  "$LAB/venv/bin/python" "$GB_ROOT/scripts/offline/run_native.py" --lab "$LAB" --source "$GB_SOURCE_ROOT" -- -m dramatiq app.workers.tasks \
  --processes 1 --threads 2

systemd-run --user --unit=guildbox-manual-r1-web \
  --property=WorkingDirectory="$LAB/src/frontend" \
  /usr/bin/env -i PATH="$NODE_BIN_DIR:/usr/bin:/bin" HOME="$LAB/home" \
  "$LAB/src/frontend/node_modules/.bin/vite" preview \
  --host 127.0.0.1 --port 5187 --strictPort
```

### Verificação, seeds e encerramento

```bash
systemctl --user is-active guildbox-manual-r1-{pg,redis,ollama,api,worker,web}
curl --noproxy '*' -fsS http://127.0.0.1:8017/health
curl --noproxy '*' -fsS -o /dev/null -w '%{http_code}\n' http://127.0.0.1:5187/
journalctl --user -u guildbox-manual-r1-worker -n 20 --no-pager
journalctl --user -u guildbox-manual-r1-ollama -n 30 --no-pager
```

Os seis serviços devem estar ativos, API health OK, frontend HTTP 200,
worker ready e Ollama com cloud desabilitado e compute CPU. Acesse
http://127.0.0.1:5187 pelo navegador do host. Para criar a demo e indexar,
siga [README — dados de demonstração](../README.md#dados-de-demonstração-e-primeiro-teste).
Na primeira aplicação manual do seed, 23 itens estruturados foram criados,
com 27 embeddings gerados (incluindo seções do Perfil). O seed não cria
contas nem funcionários; a indexação explícita foi necessária naquela execução.

Para desligar, confirme antes que as unidades pertencem ao LAB e execute:

```bash
systemctl --user stop guildbox-manual-r1-web guildbox-manual-r1-worker \
  guildbox-manual-r1-api guildbox-manual-r1-ollama \
  guildbox-manual-r1-redis guildbox-manual-r1-pg
```

Não use kill por padrão de nome/PID nem `make local-down` para este LAB.
As unidades transitórias desaparecem após o encerramento/reboot; retome com
os comandos anteriores, preservando pgdata, storage e modelos. Redis neste
LAB não persiste a fila; encerre após concluir tarefas pendentes. Não há
atualização automática do snapshot de código da branch pai.

## 7. Preparação de uma máquina nova

Antes da atividade, descubra quais binários e artefatos o workspace realmente
oferece. Rode `make doctor` para inventário; não presume sudo, internet, GPU,
Docker ou permissão de namespace. Se não houver make, os scripts Bash
documentados na seção 3 oferecem os mesmos comandos.

### Com acesso autorizado à internet

Exemplo para Ubuntu 24.04 x86_64, somente se o operador possuir permissão
administrativa e puder instalar os pacotes. A instalação de pacotes pode
iniciar serviços padrão do SO; não executar em host compartilhado sem
aprovação. Verifique a distribuição e a disponibilidade antes:

```bash
sudo apt-get update
sudo apt-get install git make bash curl ca-certificates openssl python3.12 \
  python3.12-venv postgresql-16 postgresql-16-pgvector postgresql-contrib \
  redis-server util-linux iproute2
```

Instale também Node 22.12+ (ou uma versão suportada pelo Vite) com npm,
e Ollama compatível com a arquitetura, usando o método oficial do fornecedor
ou binários já disponibilizados. Não assuma que o Node do apt atende ao Vite.
Para E2E, provisione Chromium/Chrome. O modo Docker opcional necessita Docker
Engine e plugin Compose, instalados pelo administrador conforme a distribuição;
não necessita de PostgreSQL, Redis, Python, Node ou Ollama no host.

Prepare os wheels/cache npm na fase conectada (`make prepare MODE=offline`)
e os pesos/manifests de llama3.2:3b e embeddinggemma:latest num store dedicado.
Use a origem autorizada dos modelos, confirme hashes e licenças e preserve
o diretório inteiro. Não distribua modelos, imagens ou dependências sem direito.
Em máquina nova com Docker, `make install` prepara as imagens e `make up`
pode baixar modelos ausentes. Não é prova de execução sem Docker.

### Sem acesso à internet desde a chegada

O checkout Git sozinho não contém binários do SO, wheels, cache npm nem pesos.
Solicite provisionamento autorizado do ambiente Linux e dos artefatos antes
da atividade. Os pacotes de sistema e seus pré-requisitos precisam estar
instalados ou disponíveis em repositório local compatível com o SO/arquitetura;
não há instalador universal sem acesso ao sistema. Para o LAB nativo:

- PostgreSQL 16 com extensões vector, pg_trgm e btree_gist; Redis, Python 3.12
  com venv/pip, Node/npm, Ollama, util-linux, iproute2, Bash, curl e make.
- Wheelhouse compatível com a versão Python e arquitetura, manifesto SHA-256
  e cache npm preparado a partir dos locks versionados.
- Store Ollama íntegro com os dois modelos; defina revisão/digest do embedding.
- Permissão para o mecanismo de isolamento de rede existente, sem contornar
  restrições do workspace. Caso indisponível, registrar o bloqueio e consultar
  o responsável pelo ambiente.

Use `GB_LAB`, `GB_WHEELHOUSE`, `GB_WHEELHOUSE_SHA256`, `GB_NPM_CACHE`
e `GB_OLLAMA_MODELS` para indicar os artefatos provisionados. Execute
`make init MODE=offline` para conferir e, após o gate de segurança R2, siga
`make install MODE=offline` e `make up MODE=offline`. Não tente baixar
pacotes ou modelos durante a fase offline. O teste de instalação em outro
sistema operacional limpo e a homologação deste Makefile no modo isolado
continuam pendentes; não declarar prontidão do workspace desconhecido.

### Pipeline Make

Os comandos `make test-fast`, `make test`, `make test-integration`,
`make test-frontend`, `make smoke`, `make eval`, `make eval-fake` e
`make eval-tools` aceitam MODE=offline ou MODE=docker (default).
O modo MODE=host serve para avaliação do LAB manual previamente preparado
(GB_LAB, GB_SOURCE_ROOT); a partida e parada manual continuam no supervisor
da seção 6. Os dados e dependências são locais ao LAB, não ao Git.

## 8. Avaliação do sistema quando a máquina remota é desconhecida

### Inventário antes de implementar

A partir da raiz de um checkout limpo:

```bash
bash scripts/offline/doctor.sh
# Equivalente, se make estiver disponível:
make doctor
```

O inventário não instala nada nem presume acesso de rede. Confirme com o
administrador do workspace quais dependências já existem, se há permissão de
instalação, capacidade de CPU/RAM/disco, importação autorizada de artefatos e
isolamento de rede. O assistente de programação do workspace não é, por si,
um endpoint de inferência disponível para o GuildBox. Não use sua sessão,
credenciais ou interface como substituto da API da aplicação.

### Níveis de avaliação do GuildBox

| Avaliação | Requisitos adicionais | O que demonstra |
|---|---|---|
| Contratos de provedores e grounding (`test-fast`) | Python + dependências | Regressão determinística; sem modelo e sem banco ativo |
| Harness do planner (`eval-fake`) | Python + dependências | 87 casos com oráculo; funcionamento do avaliador, não qualidade da IA |
| Frontend | Node/npm + dependências | Lint, testes de componentes e build |
| Backend/integração (`test`, `test-integration`) | PostgreSQL + extensões, banco de teste migrado | Persistência, regras de negócio, retrieval com embeddings de teste, runtime |
| Smoke real | Ollama, chat e embedding provisionados | Comunicação e dimensão do embedding; não acurácia |
| Planner real (`eval`, `eval-tools`) | Provedor de chat/roteador real e modelo compatível | Rotas, estado, latência e fallback |
| RAG/atendimento real | Stack, chat e embedding reais, índice atualizado | Respostas fundamentadas e fontes recuperadas |
| Jornada de agenda | Stack e dados sintéticos; E2E quando disponível | Persistência de reservas, não apenas uma resposta textual |

As fixtures simulam as chamadas de IA e usam embeddings determinísticos
quando apropriado. Um vetor fake não mede qualidade semântica. O resultado
do oráculo não pode ser apresentado como acurácia real do LLM. O marcador
no_db não garante sozinho que todos os testes da suíte dispensem PostgreSQL.
Se um requisito não estiver disponível, registre o nível como NÃO AVALIADO,
sem substituir a métrica por outra ou reduzir metas.

### Contingência: Python disponível, sem Ollama ou PostgreSQL ativo

Este caminho executa somente o subconjunto focal de contratos e o avaliador
fake; não inicia a aplicação e não substitui o ambiente offline completo.
Use um checkout limpo (sem backend/.env), wheelhouse previamente fornecido,
Python 3.12 com venv/pip e Bash. Antes, confira o manifesto SHA-256 das wheels.
No exemplo, o wheelhouse e manifesto já foram provisionados em um LAB de
artefatos; ajuste o caminho conforme o ambiente. Sem wheels ou dependências
Python já instaladas, a execução continua bloqueada.

```bash
export GB_WHEELHOUSE="$HOME/guildbox-offline-lab/prep/wheelhouse"
export GB_WHEELHOUSE_SHA256="$HOME/guildbox-offline-lab/prep/wheelhouse.sha256"
(cd "$GB_WHEELHOUSE" && sha256sum --quiet -c "$GB_WHEELHOUSE_SHA256")
export GB_LAB="$(mktemp -d /tmp/guildbox-contracts.XXXXXX)"
export GB_SOURCE_ROOT="$(pwd)"
export GB_TEST_MODE=host
python3.12 -m venv "$GB_LAB/venv"
"$GB_LAB/venv/bin/python" -m pip install --no-index \
  --find-links "$GB_WHEELHOUSE" \
  -r backend/requirements-offline.lock.txt \
  -r backend/build-requirements-offline.lock.txt
"$GB_LAB/venv/bin/python" -m pip check
python3.12 - <<'PY'
import os
import secrets
from pathlib import Path
lab = Path(os.environ["GB_LAB"])
for name in ("home", "pgsock", "redis", "storage"):
    (lab / name).mkdir(mode=0o700)
template = Path("backend/.env.offline.example").read_text()
path = lab / "offline.env"
path.write_text(template.replace("@LAB@", str(lab))
                        .replace("@JWT@", secrets.token_hex(32))
                        .replace("@WEBHOOK@", secrets.token_hex(24)))
path.chmod(0o600)
PY
bash scripts/offline/test-pipeline.sh regressao
bash scripts/offline/test-pipeline.sh fake
```

Os endereços do template são sintéticos e o socket PostgreSQL desse LAB não
tem servidor ativo. Não execute smoke, planner real, index, seed, integração
ou suíte completa nessa configuração. O wrapper mantém o banco de teste
distinto, a suíte fixa endpoints fictícios e bloqueia o transporte do
provedor. Use apenas quando permitido pelo workspace; não é uma prova de
isolamento de rede do SO. O subconjunto foi verificado em configuração
temporária sem servidor PostgreSQL naquele socket nem store de modelos,
reutilizando uma venv já preparada: 103/103 contratos e 87/87 casos fake.
A reinstalação integral desse roteiro em outra máquina ainda não foi
validada.

### Se modelos reais estiverem disponíveis

Provisione llama3.2:3b e embeddinggemma:latest (768 dimensões) no store
autorizado de Ollama, com manifests e blobs íntegros; os pesos de referência
somam aproximadamente 2,6 GB. O runtime Ollama também precisa existir.
Os modelos não devem ser substituídos silenciosamente entre baseline e
avaliação final. Um servidor local OpenAI-compatible pode ser alternativa
quando autorizado e compatível com os contratos; smoke/eval específicos de
Ollama não validam automaticamente outro fornecedor. Se o modelo de
embedding mudar, a identidade do índice deve mudar e os dados devem ser
reindexados antes da avaliação. Sem inferência real, não medir assertividade
real do atendimento ou relevância semântica.

### Registro mínimo antes e depois

Execute os mesmos níveis que o ambiente suporta antes da implementação
e depois, com o mesmo modelo/revisão, configuração, fixtures e conjunto de
casos. Registre comando, revisão do código, resultados e limitações em
cada rodada. O avaliador real do planner calcula acurácia geral e por grupo,
acurácia nos casos convertidos e com estado, p50/p95 e fallback; os gates
existentes não devem ser afrouxados. Para respostas RAG, avalie fatos,
fontes e comportamento quando a informação não existe. Para agenda,
confirme registros no banco. Playground é efêmero e não comprova reserva.

Não é necessário implementar um comparador. Guarde a saída de cada etapa
para inspeção manual. Os testes avaliam o GuildBox, independentemente de
qual agente de programação editou seu código.
