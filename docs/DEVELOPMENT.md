# GuildBox — Desenvolvimento

## Escolha do ambiente

Para Linux nativo sem Docker, GPU ou internet durante a execução, siga
[OFFLINE.md](OFFLINE.md) e suas ressalvas de segurança/isolamento. O stack
offline exige artefatos e modelos previamente provisionados. Os comandos
`make local-*` abaixo são do ambiente tradicional **com Docker**; não são
uma alternativa offline ao bootstrap nativo.

## Ambiente Docker de avaliação (recomendado para clone novo)

Use `make doctor`, `make init`, `make install`, `make up` e `make health` na
raiz. O novo projeto Compose `guildbox-eval` possui PostgreSQL e banco de
 testes próprios, Redis e Ollama local, sem exigir o container histórico.
Use `make test-fast`, `make test`, `make test-frontend`, `make smoke`,
`make eval`, `make seed EMAIL=...`, `make index EMAIL=...` e `make down`.
Portas e preparação de artefatos: [README](../README.md). A primeira instalação
requer acesso às imagens, dependências e modelos; não equivale ao modo sem Docker.
A configuração Compose foi validada; build e partida integral desse novo stack
ainda não foram executados. Os alvos `local-*` abaixo são históricos.

## Ambiente local com Compose (histórico)

| Serviço | Host | Uso |
|---|---|---|
| Frontend | `http://localhost:5173` | React/Vite |
| API | `http://localhost:8000` | FastAPI |
| Swagger | `http://localhost:8000/docs` | contrato interativo |
| PostgreSQL | `localhost:5434` | `guildbox-pg-dev` + pgvector |
| Redis | `localhost:56379` | Dramatiq |
| Ollama | `http://localhost:11435` | embeddings locais |

Chat, planner, agenda V2 e embeddings usam os seletores e endpoints próprios
do `backend/.env`. Ollama Cloud é opcional; configure `ollama` local ou
`openai_compatible` conforme [OFFLINE.md](OFFLINE.md#1-configuração-por-função-d01d02).
No Compose, use endpoints alcançáveis a partir dos containers. Zernio continua
externa para testes reais do Instagram.

## Inicialização

```bash
make local-init
make local-up
```

`local-init` cria modelos ausentes sem sobrescrever segredos. `local-up`:

1. reutiliza o container persistente `guildbox-pg-dev`;
2. sobe Redis e Ollama;
3. garante o modelo local de embeddings;
4. executa `alembic upgrade head`;
5. inicia API, worker e frontend.

Comandos:

```bash
make local-ps
make local-logs
make local-down
make local-restart
```

`local-down` e `local-restart` não apagam volumes. Não use `down -v` se quiser
preservar banco, Redis, documentos e modelos.

## Persistência

- PostgreSQL: container `guildbox-pg-dev`, volume `guildbox-pg-data`;
- Redis: volume `guildbox-dev-redis`;
- Ollama: volume `guildbox-dev-ollama`;
- documentos: `local-documents/storage/`, ignorado pelo Git;
- migrations alteram schema, nunca alimentam dados.

Seed idempotente da agenda:

```bash
make local-seed-scheduling-demo
```

Ele atua somente sobre a Company encontrada pelo e-mail `ciro@ciro.com`.

Seed idempotente de conhecimento fictício de barbearia:

```bash
make local-seed-barbershop-knowledge-demo
```

Ele cria ou atualiza a Base `Barbearia Vintage Demo`, associa aos Agents da
Company de `ciro@ciro.com`, popula regras, FAQ, serviços e produtos
estruturados, e também cria vínculos básicos de agenda para Ana/Rafael.

Para usar uma Base já criada, execute diretamente no container:

```bash
docker compose --env-file docker/.env -f docker/docker-compose.yml exec -T -e PYTHONPATH=/app api \
  python /app/scripts/seed_barbershop_knowledge_demo.py \
    --email ciro@ciro.com \
    --base-name "Nome da sua Base"
```

Arquivos CSV para upload manual e teste de embeddings ficam em:
`local-documents/empresa-demo/barbearia-vintage/`.

Para depurar por que uma mensagem caiu em determinada camada:

```bash
make local-debug-agent-message MESSAGE="Vocês têm estacionamento?"
```

Esse comando é de diagnóstico, não de envio ao canal. A interpretação atual
é baseada no planner por inferência e nas fontes consultadas; o roteamento
determinístico e as respostas instantâneas foram removidos na spec 0009.

Exemplo para uma frase real da conversa:

```bash
make local-debug-agent-message MESSAGE="Legal, pode me falar qual o valor do corte?"
```

Use esse diagnóstico para examinar a decisão do planner, as fontes recuperadas
e as mensagens construídas, sem enviar atendimento. Pode chamar o planner
e o provedor de embeddings; não chama o modelo principal.

A avaliação vigente é a do roteador (specs 0008–0009), não a antiga avaliação
determinística de intenções:

```bash
make local-eval-router
make local-eval-router ARGS="--json --check"
```

Os casos estão em `backend/evaluations/router_cases.json`. O script aceita
`--id`, `--group`, `--mode llm|tools` e `--provider ollama|fake`.
O modo fake verifica o harness, não a qualidade de um modelo real.
A execução com provedor real pode demorar em CPU; não reduzir as metas
originais para obter aprovação. No LAB nativo isolado, use
`scripts/offline/guildbox-offline.sh run python scripts/evaluate_router.py --json --check`
conforme o guia offline.

## Zernio local

Valores de `CHANNEL_DELIVERY_MODE`:

| Valor | Comportamento |
|---|---|
| `disabled` | nenhuma entrega |
| `simulated` | recibo local, somente development/test |
| `zernio_manual` | envio real após autorização do Owner |
| `zernio_auto` | envio real automático após persistência |

`ZERNIO_SEND_ENABLED=true` é uma segunda trava obrigatória nos modos reais.
Os exemplos versionados usam `disabled/false` por segurança.

Webhook público:

```text
https://SEU-TUNEL/api/v1/webhooks/zernio
```

Se o túnel mudar, revise também `ZERNIO_CONNECT_CALLBACK_URL`.

## Frontend avulso (com API já provisionada)

Este procedimento não inicializa banco, Redis, worker ou IA. `npm install`
pode acessar a internet; para execução offline completa use [OFFLINE.md](OFFLINE.md).
Não sobrescreva um `.env` existente.

Frontend:

```bash
cd frontend
test -f .env || cp .env.example .env
npm install
npm run dev
```

`VITE_API_URL` deve terminar em `/api/v1`.

Backend e testes usam a configuração de `backend/.env.example` como inventário.
Nunca versione `backend/.env`.

## Validação

Backend:

```bash
cd backend
./.venv/bin/ruff check .
./.venv/bin/pytest -q
./.venv/bin/alembic check
```

A suíte exige `DATABASE_URL_TEST` (diferente de `DATABASE_URL`) com o schema
em `head` (`DATABASE_URL=$DATABASE_URL_TEST ./.venv/bin/alembic upgrade head`)
e **não** precisa de nenhuma chave de provedor. `tests/conftest.py` fixa,
antes de importar `app`, as variáveis de roteamento, provedores e entrega
(Ollama falso, classificadores e extractor desligados, agenda V1, entrega
`disabled`, Zernio sem chave, Redis numa porta fechada), sobrescrevendo o
`.env`; o resultado é o mesmo com o `.env` do exemplo ou o de
desenvolvimento. Chamadas não mockadas ao Ollama falham rápido com
`AIProviderError` (transporte que recusa a conexão) e os embeddings de
retrieval/indexação são determinísticos por hash; testes que precisam do
provedor real de embeddings usam `@pytest.mark.real_embedding_contract`.

Frontend:

```bash
cd frontend
npm run lint
npm test -- --run
npm run build
```

Schema local:

```bash
docker compose -f docker/docker-compose.yml exec -T api alembic current
docker compose -f docker/docker-compose.yml exec -T api alembic check
```

## Produção preparada

```bash
make prod-init
make prod-up
make prod-restart
```

O Compose de produção não cria banco, Redis ou Ollama. URLs externas devem vir
de `backend/.env.production`. `prod-up` ainda não foi validado para operação
real; revisar CORS, segredos, migrations, backups e integrações antes do uso.
