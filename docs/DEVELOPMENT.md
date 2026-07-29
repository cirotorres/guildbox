# GuildBox — Desenvolvimento

## Ambiente local

| Serviço | Host | Uso |
|---|---|---|
| Frontend | `http://localhost:5173` | React/Vite |
| API | `http://localhost:8000` | FastAPI |
| Swagger | `http://localhost:8000/docs` | contrato interativo |
| PostgreSQL | `localhost:5434` | `guildbox-pg-dev` + pgvector |
| Redis | `localhost:56379` | Dramatiq |
| Ollama | `http://localhost:11435` | embeddings locais |

Chat usa as variáveis Ollama Cloud do `backend/.env`. Zernio continua externa
para testes reais do Instagram.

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

Esse comando não envia mensagem nem cria resposta. Ele mostra intenção,
ranking, captura de agenda, resposta instantânea e fontes estruturadas.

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

## Execução sem Compose

Frontend:

```bash
cd frontend
cp .env.example .env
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
