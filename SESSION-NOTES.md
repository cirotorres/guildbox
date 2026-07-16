# Notas de Sessão — GuildBox Backend

> Registro do que foi feito para servir de ponto de partida na próxima sessão.
> **Data:** 2026-07-08

---

## Estado atual

Backend FastAPI iniciado (monólito modular, conforme `.ai/02-architecture.md`).
Estrutura base + **autenticação** + **gestão de canais** + **gestão de empresa
e equipe** da **Fase 1 (MVP)** implementados e testados.

- ✅ `29 passed` no pytest (auth + channels + companies + health), contra o Postgres de dev.
- ✅ Migrações aplicadas: `50cacaa28acc` (companies/users) → `bae514ece66e`
  (channels) → `834da0591610` (invitations).
- ✅ `ruff check` limpo.

---

## Decisões autorizadas por você

1. **Organização por módulo de negócio** (não por camada técnica). Cada módulo
   carrega router/service/repository próprios.
2. **`core/` e `shared/` separados**: `core/` = infra (config, DB, security);
   `shared/` = domínio reutilizável (mixins de modelo, schemas comuns).
3. **Alembic autorizado** para migrations.
4. **Postgres de dev em Docker** com o nome do projeto (`guildbox`).
5. **Company NÃO tem login.** Quem autentica é o **User** (email + senha vivem
   nele). Company é a fronteira do tenant; é resolvida via `user.company_id`.
6. **Email único global** (login sem seletor de empresa) — padrão adotado.
7. Seguir para o **fluxo de auth** (signup + login + /me).

---

## Decisões técnicas tomadas no caminho (justificadas)

- **`knowledge/` como módulo próprio** (não citado literalmente no doc de
  arquitetura): conhecimento é conceito central de negócio (BR-025..029) e
  pertence à Company, não ao Agent.
- **SQLAlchemy 2.0 + Alembic**: docs não citavam ORM; escolha padrão para
  FastAPI + PostgreSQL.
- **JWT (python-jose) + bcrypt** para autenticação.
- **BR-002 garantida no banco**: índice único parcial
  `uq_one_owner_per_company (company_id) WHERE role='owner'` — não só em código.
- **Troca de `passlib` por `bcrypt` direto**: passlib 1.7 (2020, sem
  manutenção) quebra com bcrypt 5.x (`ValueError: password > 72 bytes`). Como o
  hashing estava isolado em `core/security.py`, a troca tocou 1 arquivo só.
  Truncamento de 72 bytes documentado (evitado pré-hash SHA-256 = complexidade
  prematura para o MVP).

---

## O que foi implementado

### Infraestrutura / esqueleto
- `backend/pyproject.toml`, `Dockerfile`, `.env.example`, `.env` (dev, local),
  `.gitignore`, `alembic.ini`.
- `app/core/`: `config.py` (pydantic-settings), `database.py` (engine+session),
  `security.py` (bcrypt + JWT), `exceptions.py` (DomainError + handlers).
- `app/shared/models/base.py`: `Base`, mixins `UUIDPrimaryKeyMixin`,
  `TimestampMixin`, `TenantMixin`.
- `app/main.py` + `app/api/router.py` (agrega módulos sob `/api/v1`).
- Stubs dos módulos: `channels/` (+ `adapters/base.py`, `instagram.py`),
  `agents/`, `knowledge/`, `conversations/`, `ai/` (engine, context_builder,
  retrieval, validator, provider), `workers/` (broker Dramatiq + tasks).
- `billing/plans.py`: limites Basic/Pro centralizados (BR-013..015).
- `docker/docker-compose.yml`: api, worker, postgres(pgvector), redis, minio.

### Domínio: Company + User
- `companies/models.py`: `Company` (raiz do tenant, sem credenciais) e `User`
  (email, password_hash, role owner/operator).
- Migration inicial `50cacaa28acc` (tabelas companies e users + índices).

### Auth (Fase 1)
- `companies/schemas.py`, `companies/repository.py`, `companies/service.py`
  (`create_company_with_owner` — empresa + owner na mesma transação).
- `auth/service.py` (signup, authenticate, issue_token), `auth/schemas.py`,
  `auth/router.py`.
- `api/deps.py`: `get_current_user` (do JWT) e `get_current_company`
  (via `user.company_id`) — início do isolamento multi-tenant.

**Endpoints ativos (auth):**
- `POST /api/v1/auth/signup` → cria Company + Owner, retorna token.
- `POST /api/v1/auth/login` → JWT bearer (form OAuth2).
- `GET  /api/v1/auth/me` → usuário autenticado.
- `GET  /health`.

### Canais (Fase 1) — sessão 2026-07-08 (2)
Módulo `channels` completo: entidade + gestão. **Decisões desta sessão:**
- **Só Instagram no MVP.** `ChannelType` inclui `whatsapp` (o enum casa com os
  limites de plano), mas criar canal WhatsApp é bloqueado no service → 400
  "disponível na Fase 2" (roadmap).
- **Owner-only nas mutações** (BR-005/006): novo `require_owner`/`CurrentOwner`
  em `api/deps.py`. Criar/editar/remover exigem Owner; listar/obter, qualquer
  autenticado. Operators existem via convite e recebem 403 nas mutações
  exclusivas do Owner.
- **Fora de escopo:** integração real com a Meta (OAuth Instagram + webhooks).
  Só a entidade e a gestão foram feitas; `InstagramAdapter` real fica p/ depois.
- `Channel` usa `TenantMixin` (company_id + índice). `external_account_id`
  nullable (conta externa — BR-011 — só preenchida ao conectar). `is_active`
  default False: canal nasce inativo.
- Limite de plano (BR-013) validado via `billing/plans.py` + `count_by_type`.
- Isolamento Multi-Tenant: repository sempre escopa por `company_id`; canal de
  outra empresa retorna 404 (não vaza existência).

**Endpoints ativos (channels):** todos sob `/api/v1/channels`
- `POST   /`            → conectar canal (Owner), nasce inativo.
- `GET    /`            → listar canais da empresa.
- `GET    /{id}`        → obter (404 se de outro tenant).
- `PATCH  /{id}`        → renomear / ativar-desativar (Owner).
- `DELETE /{id}`        → remover (Owner).

### Empresas + equipe (Fase 1) — sessão 2026-07-08 (3)
Módulo `companies` fechado para o pilar "Gerenciamento da empresa" +
"Usuários" do MVP. **Decisões desta sessão:**
- Company continua sem credenciais; autenticação segue exclusivamente em User.
- Owner pode ver/editar a própria empresa, listar usuários, convidar Operators,
  revogar convites e remover Operators.
- Operator é criado apenas via convite aceito; a role é fixada no servidor e
  nunca vem do payload do cliente.
- Convite tem ciclo próprio (`pending`, `accepted`, `revoked`) e expiração
  configurável (`INVITATION_EXPIRE_HOURS`, padrão 168h).
- O token do convite nunca é exposto nas respostas da API; trafega apenas pelo
  link enviado por e-mail.
- E-mail passa por `core/email.py`: sem `RESEND_API_KEY`, usa
  `ConsoleEmailSender` (dev/testes, sem rede); com chave, usa Resend.
- Envio de e-mail acontece antes de persistir o convite; se o provedor falhar,
  não fica convite pendente órfão no banco.
- Isolamento Multi-Tenant: usuários/convites são sempre escopados pela empresa
  do token; dados de outra empresa retornam 404 quando aplicável.

**Endpoints ativos (companies):** todos sob `/api/v1/companies`
- `GET    /me`                         → dados da empresa autenticada.
- `PATCH  /me`                         → editar nome da empresa (Owner).
- `GET    /users`                      → listar usuários da empresa (Owner).
- `DELETE /users/{user_id}`            → remover Operator (Owner).
- `POST   /invitations`                → convidar Operator por e-mail (Owner).
- `GET    /invitations`                → listar convites pendentes (Owner).
- `DELETE /invitations/{invitation_id}` → revogar convite pendente (Owner).

**Endpoints novos em auth para convite:**
- `GET  /api/v1/auth/invitation?token=...` → dados públicos do convite.
- `POST /api/v1/auth/accept-invitation`    → cria Operator e retorna token.

### Testes
- `tests/conftest.py` (limpa tabelas antes de cada teste).
- `tests/test_health.py`, `tests/test_auth.py` (signup, email duplicado, login,
  senha errada, /me autenticado/sem token/token inválido, 2º owner bloqueado).
- `tests/test_channels.py` (gestão de canais, limite Basic, isolamento tenant).
- `tests/test_companies.py` (empresa, convites, aceite de Operator, permissões
  Owner vs Operator, remoção de usuários e isolamento tenant).

---

## Ambiente de desenvolvimento

- **Postgres dev:** container `guildbox-pg-dev` (`pgvector/pgvector:pg16`),
  DB `guildbox`, **porta host 5434** (5432 e 5433 já usadas por outros
  projetos da máquina). Config em `backend/.env`.
- **Venv:** `backend/.venv`.

Comandos:
```bash
cd backend
./.venv/bin/uvicorn app.main:app --reload   # API em :8000 (docs em /docs)
./.venv/bin/pytest -q                         # testes (29 passed)
./.venv/bin/alembic upgrade head              # aplica migrations
./.venv/bin/ruff check .                      # lint

# subir o postgres de dev, se o container não estiver rodando:
docker start guildbox-pg-dev
```

---

## Pendências / próximos passos

- **Recuperação de senha** (Fase 1): agora há base de e-mail em `core/email.py`,
  então pode ser implementada sem criar nova infra. Ainda não feito.
- **Próximo módulo sugerido:** `agents/` (o Funcionário Virtual, BR-016..024) —
  núcleo do produto; depende de Channel, que já existe.
- **Integração real do Instagram** (OAuth Meta + webhooks de Direct) ainda
  pendente — só a entidade/gestão de canais foi feita nesta fase.
- Modelos das demais entidades (`04-database.md`) ainda não criados:
  Agent, Customer, Conversation, Message, Knowledge, Document.
- Aviso benigno nos testes: `StarletteDeprecationWarning` (httpx/testclient) —
  não afeta funcionamento.
