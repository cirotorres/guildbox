# GuildBox — Mapa do backend

Guia de localização: onde cada coisa vive em `backend/`, para chegar ao arquivo
certo sem reler o projeto. O "como funciona" está em
[TECNICO.md](TECNICO.md); o contrato HTTP para o frontend está em
[../API.md](../API.md).

Levantado em 2026-10-08 a partir do código (109 rotas enumeradas pelo FastAPI,
34 migrations, 37 tabelas) e atualizado na spec 0003 em 2026-10-27 (111
operações no OpenAPI, 36 migrations, 38 tabelas: entram `company_profiles` e
`customer_policies`, sai `company_rules`). Caminhos abaixo são relativos a
`backend/`.

## 1. Convenções de leitura

- Todo módulo de negócio segue, quando precisa:
  `router.py → schemas.py → service.py → repository.py → models.py`.
  `router` só faz HTTP e autenticação; `service` guarda regras; `repository`
  faz consultas filtradas por `company_id`; `models` é persistência.
- Prefixo global da API: `/api/v1`. Os prefixos por módulo estão em
  `app/api/router.py`.
- Permissões nas tabelas de rotas: **público** (sem token), **autenticado**
  (`CurrentUser`), **Owner** (`CurrentOwner`), **Operator** (`CurrentOperator`).
  Regras adicionais de papel aplicadas dentro do `service` aparecem na coluna
  de descrição.
- Enums são persistidos como `String`; unicidades de negócio são índices únicos
  parciais no PostgreSQL. Nenhum modelo declara `relationship()`.

## 2. Árvore anotada

```text
backend/
├── alembic.ini                 script_location=migrations; URL vem das Settings
├── pyproject.toml              deps, ruff (line 100, py312), pytest (marker no_db)
├── Dockerfile                  mesma imagem para api e worker
├── .env.example                inventário comentado de TODAS as variáveis
├── evaluations/
│   ├── intent_cases_50.json    50 frases versionadas para regressão de intenção
│   └── router_cases.json       87 casos do roteador por inferência (spec 0008)
├── migrations/
│   ├── env.py                  importa todos os models; URL = settings.database_url
│   └── versions/               38 revisões lineares; head ba8b08f2edcc
├── scripts/                    utilitários de operação local (sem HTTP/auth)
├── tests/                      pytest contra PostgreSQL real (DATABASE_URL_TEST)
│   └── fixtures/               payloads Zernio e eventos de canal
└── app/
    ├── main.py                 cria FastAPI, CORS, handlers, /health, inclui api_router
    ├── api/
    │   ├── router.py           agrega os routers sob /api/v1
    │   └── deps.py             JWT → User → Company; require_owner / require_operator
    ├── core/
    │   ├── config.py           Settings (pydantic-settings) + get_settings()
    │   ├── database.py         engine, SessionLocal, get_db
    │   ├── security.py         bcrypt, JWT (sub, exp, ver), tokens opacos
    │   ├── email.py            ConsoleEmailSender | ResendEmailSender
    │   └── exceptions.py       DomainError → {"detail": ...} com status_code
    ├── shared/
    │   ├── models/base.py      Base, UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin
    │   └── schemas.py          Page[T] (sem uso hoje)
    ├── billing/plans.py        Plan basic|pro e PLAN_LIMITS (desligado por padrão)
    ├── auth/                   signup, login, /me, convite (aceite), reset de senha
    ├── companies/              Company, User, Invitation, CompanyProfile; equipe e convites
    │   ├── profile.py          Perfil da Empresa: campos, completude, seções do índice
    │   └── readiness.py        checklist de prontidão da operação
    ├── channels/               Channel lógico, Zernio Connect, webhook, gateway
    │   ├── router.py           CRUD + connection/health/disconnect + callback
    │   ├── webhook_router.py   POST /webhooks/zernio (HMAC, limite de corpo)
    │   ├── connections.py      start_connect / refresh_health / disconnect
    │   ├── gateway.py          eventos normalizados, auditoria, reconciliação
    │   └── adapters/
    │       ├── base.py         contratos de entrega e erros (retryable/permanent/uncertain)
    │       ├── zernio.py       parsing de payloads e resolução de tenant
    │       ├── zernio_connections.py  cliente httpx: profiles, connect URL, health
    │       ├── zernio_delivery.py     cliente httpx: envio de DM
    │       └── instagram.py    stub sem implementação (código morto)
    ├── agents/                 Funcionário Virtual: CRUD, ativação, change requests
    │   └── suggestions.py      sugestões determinísticas a partir do Perfil
    │   └── availability.py     is_available(agent, at) pelo weekly_schedule
    ├── agent_runtime/          turno do Agent: roteador (llm|deterministic) → capabilities → IA
    │   ├── runtime.py          run_agent_turn; executor por rota do planner
    │   ├── planner.py          contrato PlannerDecision e plan_turn (spec 0008)
    │   ├── planner_prompt.txt  system versionado do planner
    │   ├── replies.py          respostas fixas (handoff, recusa, esclarecimento, sociais)
    │   ├── guardrails.py       pedido explícito de humano antes do planner
    │   ├── human_offer.py      leitura regex da oferta de humano (modo deterministic)
    │   ├── capabilities.py     AgentTurnContext/Result, AgentTurnKind
    │   ├── intents.py          AgentIntent + roteador determinístico (regex)
    │   ├── intent_classifier.py  candidatos, calibração, políticas, LLM opcional
    │   ├── intent_embeddings.py  exemplos por intenção + ranking por cosseno
    │   └── scheduling.py       AppointmentCapability (V1) e AppointmentCapabilityV2
    ├── ai/                     AI Engine: provider, retrieval, contexto, validação
    │   ├── router.py           playground e knowledge-search
    │   ├── engine.py           run_for_agent / run_playground
    │   ├── provider.py         OllamaProvider (chat(messages) e embed) + builders por papel
    │   ├── retrieval.py        search_knowledge: estruturado (semântico+lexical) + documentos
    │   ├── context_builder.py  build_agent_messages: system/histórico/turno com orçamentos
    │   ├── instant_responses.py respostas fixas sem LLM
    │   ├── validator.py        SAFE_FALLBACK, HUMAN_OFFER_FALLBACK, [NEEDS_HUMAN], leak_check
    │   ├── usage.py            AIUsageRecord (telemetria do chat principal)
    │   └── models.py           ai_usage_records
    ├── knowledge/              Bases (principal), políticas, FAQ, produtos, serviços, onboarding
    │   ├── structured_indexing.py  embeddings de itens estruturados e do Perfil (rebuild total)
│   ├── catalog_lookup.py   consulta estruturada do catálogo (pg_trgm) e query_from_message
│   ├── pricing.py          format_price: única formatação de preço (pt-BR)
    │   ├── onboarding.py       respostas → preview por destino (puro, sem DB)
    │   ├── onboarding_templates.py  carrega/valida JSON de templates (target, scope)
    │   └── onboarding_templates/default_business_v2.json  template atual (v1 só leitura)
    ├── documents/              CSV/XLSX: upload, parser, chunking, indexação
    │   ├── storage.py          LocalDocumentStorage (único backend implementado)
    │   ├── parser.py           CSV/XLSX → JSONL + schema + preview
    │   ├── processing.py       worker: process_document_by_id
    │   ├── chunking.py         JSONL → chunks por planilha/linhas/caracteres
    │   └── indexing.py         worker: index_document_by_id (lotes de embeddings)
    ├── conversations/          Customer, Conversation, Message, ConversationJob
    │   ├── pipeline.py         accept_inbound_message / process_inbound_message
    │   ├── outbox.py           jobs duráveis, lease, retry, dead-letter, adapters
    │   └── service.py          estados, handoff, resposta humana, lease de IA
    ├── scheduling/             agenda: dados, slots, reservas, fluxo V1 e V2
    │   ├── service.py          list_available_slots / create_confirmed_appointment
    │   ├── core.py             fachada usada pelo runtime (V1)
    │   ├── conversation.py     fluxo conversacional V1 (rascunho)
    │   ├── parser.py / resolver.py / slots.py / policy.py / responses.py  V1
    │   ├── extractor.py        LLM pequeno opcional para extrair JSON de agenda
    │   ├── confirmation.py / drafts.py   criação a partir do rascunho (V1)
    │   └── agent_v2/           especialista de agenda V2 (sessão, prompts, adapter)
    └── workers/
        ├── broker.py           RedisBroker(effective_redis_url)
        └── tasks.py            7 actors Dramatiq + middleware de recuperação da reindexação
```

## 3. Pontos de entrada

| Entrada | Arquivo | Comando / gatilho |
|---|---|---|
| API HTTP | `app/main.py` | `uvicorn app.main:app` (Compose: `api`) |
| Worker | `app/workers/tasks.py` | `dramatiq app.workers.tasks` (Compose: `worker`) |
| Migrations | `migrations/env.py` | `alembic upgrade head` (Compose: `migrate`, antes da API) |
| Testes | `tests/conftest.py` | `pytest -q` (exige `DATABASE_URL_TEST` ≠ `DATABASE_URL`) |
| Lint | `pyproject.toml` | `ruff check .` |
| Scripts | `scripts/*.py` | `make local-*` ou `python scripts/<nome>.py` dentro do container |

Prefixos registrados em `app/api/router.py`:

| Prefixo | Router | Tag OpenAPI |
|---|---|---|
| `/auth` | `app/auth/router.py` | auth |
| `/companies` | `app/companies/router.py` | companies |
| `/channels` | `app/channels/router.py` | channels |
| `/webhooks` | `app/channels/webhook_router.py` | webhooks |
| `/agents` | `app/agents/router.py` | agents |
| `/knowledge` | `app/knowledge/router.py` | knowledge |
| `/knowledge` | `app/documents/router.py` | documents |
| `/ai` | `app/ai/router.py` | ai |
| `/conversations` | `app/conversations/router.py` | conversations |
| `/scheduling` | `app/scheduling/router.py` | scheduling |

`GET /health` fica fora de `/api/v1` (`app/main.py`).

## 4. Rotas → função

Enumeradas do objeto FastAPI em 2026-10-08. A coluna "função" é o handler no
`router.py` do módulo; o `service` correspondente tem nome igual ou próximo.

### auth (`app/auth/router.py`)

| Método | Rota | Permissão | Função |
|---|---|---|---|
| POST | `/auth/signup` | público | `signup` (201) |
| POST | `/auth/login` | público (form OAuth2) | `login` |
| POST | `/auth/forgot-password` | público | `forgot_password` (202) |
| POST | `/auth/reset-password` | público | `reset_password` |
| GET | `/auth/me` | autenticado | `me` |
| GET | `/auth/invitation?token=` | público | `invitation_info` |
| POST | `/auth/accept-invitation` | público | `accept_invitation` (201) |

### companies (`app/companies/router.py`)

| Método | Rota | Permissão | Função |
|---|---|---|---|
| GET | `/companies/me` | autenticado | `get_my_company` |
| PATCH | `/companies/me` | Owner | `update_my_company` |
| GET | `/companies/users` | Owner | `list_users` |
| DELETE | `/companies/users/{user_id}` | Owner | `remove_user` (204) |
| POST | `/companies/invitations` | Owner | `create_invitation` (201) |
| GET | `/companies/invitations` | Owner | `list_invitations` |
| DELETE | `/companies/invitations/{invitation_id}` | Owner | `revoke_invitation` (204) |
| GET | `/companies/me/readiness` | autenticado | `get_my_company_readiness` (`companies/readiness.py`) |
| GET | `/companies/me/profile` | autenticado | `get_my_company_profile` (cria vazio) |
| PUT | `/companies/me/profile` | Owner | `replace_my_company_profile` |

### channels (`app/channels/router.py`, `app/channels/webhook_router.py`)

| Método | Rota | Permissão | Função |
|---|---|---|---|
| GET | `/channels/zernio/callback?channel_id=` | público (oculto no OpenAPI) | `zernio_connect_callback` → redirect 303 ao frontend |
| POST | `/channels` | Owner | `create_channel` (201) |
| GET | `/channels` | autenticado | `list_channels` |
| GET | `/channels/{channel_id}` | autenticado | `get_channel` |
| POST | `/channels/{channel_id}/connection` | Owner | `start_channel_connection` |
| POST | `/channels/{channel_id}/connection/health` | Owner | `refresh_channel_health` |
| POST | `/channels/{channel_id}/connection/disconnect` | Owner | `disconnect_channel` |
| PATCH | `/channels/{channel_id}` | Owner | `update_channel` |
| DELETE | `/channels/{channel_id}` | Owner | `delete_channel` (204) |
| POST | `/webhooks/zernio` | assinatura HMAC | `receive_zernio_webhook` (202) |

### agents (`app/agents/router.py`)

| Método | Rota | Permissão | Função |
|---|---|---|---|
| POST | `/agents` | Owner | `create_agent` (201) |
| GET | `/agents?channel_id=` | autenticado | `list_agents` |
| GET | `/agents/suggestions` | autenticado | `get_agent_suggestions` (antes de `/{agent_id}`) |
| GET | `/agents/change-requests?request_status=&agent_id=` | autenticado (Operator vê só as suas) | `list_change_requests` |
| GET | `/agents/change-requests/{request_id}` | autenticado | `get_change_request` |
| POST | `/agents/{agent_id}/change-requests` | Operator | `create_change_request` (201) |
| POST | `/agents/change-requests/{request_id}/approve` | Owner | `approve_change_request` |
| POST | `/agents/change-requests/{request_id}/reject` | Owner | `reject_change_request` |
| GET | `/agents/{agent_id}/knowledge-bases` | autenticado | `list_agent_knowledge_bases` (usa `knowledge.service`) |
| PUT | `/agents/{agent_id}/knowledge-bases` | Owner | `replace_agent_knowledge_bases` (usa `knowledge.service`) |
| GET | `/agents/{agent_id}` | autenticado | `get_agent` |
| PATCH | `/agents/{agent_id}` | Owner | `update_agent` |
| POST | `/agents/{agent_id}/activate` | autenticado | `activate_agent` |
| POST | `/agents/{agent_id}/pause` | autenticado | `pause_agent` |
| DELETE | `/agents/{agent_id}` | Owner | `delete_agent` (204) |

### knowledge (`app/knowledge/router.py`)

| Método | Rota | Permissão | Função |
|---|---|---|---|
| GET | `/knowledge/onboarding-templates` | autenticado | `list_knowledge_onboarding_templates` |
| GET | `/knowledge/onboarding-templates/{template_code}` | autenticado | `get_knowledge_onboarding_template` |
| POST | `/knowledge/bases` | Owner | `create_knowledge_base` (201) |
| POST | `/knowledge/bases/primary` | Owner | `ensure_primary_knowledge_base` (idempotente) |
| GET | `/knowledge/bases?include_archived=` | autenticado | `list_knowledge_bases` |
| GET | `/knowledge/bases/{knowledge_base_id}` | autenticado | `get_knowledge_base` |
| PATCH | `/knowledge/bases/{knowledge_base_id}` | Owner | `update_knowledge_base` (inclui `is_primary: true`) |
| POST | `/knowledge/onboarding-runs` | Owner | `create_knowledge_onboarding_run` (201; 409 com `draft_run_id`) |
| GET | `/knowledge/onboarding-runs` | autenticado | `list_knowledge_onboarding_runs` |
| GET | `/knowledge/onboarding-runs/{run_id}` | autenticado | `get_knowledge_onboarding_run` |
| PATCH | `/knowledge/onboarding-runs/{run_id}` | Owner | `update_knowledge_onboarding_run` |
| POST | `/knowledge/onboarding-runs/{run_id}/preview` | Owner | `preview_knowledge_onboarding_run` |
| POST | `/knowledge/onboarding-runs/{run_id}/revisions` | Owner | `create_knowledge_onboarding_revision` (201) |
| POST | `/knowledge/onboarding-runs/{run_id}/publish` | Owner | `publish_knowledge_onboarding_run` (Base principal) |
| POST | `/knowledge/bases/{id}/structured-index` | Owner | `index_structured_knowledge_base` (202 enfileirado ou 200 síncrono) |
| POST | `/knowledge/bases/{id}/policies` | Owner | `create_policy` (201) |
| GET | `/knowledge/bases/{id}/policies?include_archived=` | autenticado | `list_policies` |
| GET | `/knowledge/policies/{knowledge_id}` | autenticado | `get_policy` |
| PATCH | `/knowledge/policies/{knowledge_id}` | Owner | `update_policy` |
| POST | `/knowledge/bases/{id}/faqs` | Owner | `create_faq` (201) |
| GET | `/knowledge/bases/{id}/faqs?include_archived=` | autenticado | `list_faqs` |
| GET | `/knowledge/faqs/{knowledge_id}` | autenticado | `get_faq` |
| PATCH | `/knowledge/faqs/{knowledge_id}` | Owner | `update_faq` |
| POST | `/knowledge/bases/{id}/products` | Owner | `create_product` (201) |
| GET | `/knowledge/bases/{id}/products?include_archived=` | autenticado | `list_products` |
| GET | `/knowledge/products/{knowledge_id}` | autenticado | `get_product` |
| PATCH | `/knowledge/products/{knowledge_id}` | Owner | `update_product` |
| POST | `/knowledge/bases/{id}/services` | Owner | `create_service` (201) |
| GET | `/knowledge/bases/{id}/services?include_archived=` | autenticado | `list_services` |
| GET | `/knowledge/services/{knowledge_id}` | autenticado | `get_service` |
| PATCH | `/knowledge/services/{knowledge_id}` | Owner | `update_service` |

### documents (`app/documents/router.py`, mesmo prefixo `/knowledge`)

| Método | Rota | Permissão | Função |
|---|---|---|---|
| POST | `/knowledge/bases/{id}/documents` | Owner (multipart `file`) | `upload_document` (201) |
| GET | `/knowledge/bases/{id}/documents?include_archived=` | autenticado | `list_documents` |
| GET | `/knowledge/documents/{document_id}` | autenticado | `get_document` |
| PATCH | `/knowledge/documents/{document_id}/archive` | Owner | `archive_document` |
| GET | `/knowledge/documents/{document_id}/preview` | autenticado | `preview_document` |
| POST | `/knowledge/documents/{document_id}/reprocess` | Owner | `reprocess_document` (202, enfileira `process_document`) |
| POST | `/knowledge/documents/{document_id}/index` | Owner | `index_document` (202, enfileira `index_document`) |

### ai (`app/ai/router.py`)

| Método | Rota | Permissão | Função |
|---|---|---|---|
| POST | `/ai/agents/{agent_id}/playground` | autenticado | `run_agent_playground` |
| POST | `/ai/agents/{agent_id}/knowledge-search` | autenticado | `search_agent_knowledge` |
| POST | `/ai/agents/{agent_id}/catalog-lookup` | autenticado | `lookup_agent_catalog` (spec 0006) |

### conversations (`app/conversations/router.py`)

| Método | Rota | Permissão | Função |
|---|---|---|---|
| GET | `/conversations/customers` | autenticado | `list_customers` |
| GET | `/conversations/customers/{customer_id}` | autenticado | `get_customer` |
| GET | `/conversations/outbox/summary` | autenticado | `get_outbox_summary` |
| GET | `/conversations/outbox/jobs?job_status=&job_type=&limit=&offset=` | autenticado | `list_outbox_jobs` |
| GET | `/conversations/outbox/deliveries?job_status=&search=&limit=&offset=` | autenticado | `list_outbox_deliveries` |
| POST | `/conversations/outbox/jobs/{job_id}/requeue` | Owner | `requeue_outbox_job` |
| POST | `/conversations/outbox/jobs/{job_id}/authorize-delivery` | Owner | `authorize_outbox_delivery` (202) |
| GET | `/conversations?conversation_status=&customer_id=&channel_id=` | autenticado | `list_conversations` |
| GET | `/conversations/{conversation_id}` | autenticado | `get_conversation` |
| GET | `/conversations/{conversation_id}/messages?limit=` | autenticado | `list_messages` |
| POST | `/conversations/{conversation_id}/messages` | autenticado; service exige `human_active` e atendente atribuído | `create_human_reply` (202) |
| POST | `/conversations/{conversation_id}/request-handoff` | autenticado | `request_handoff` |
| POST | `/conversations/{conversation_id}/claim` | autenticado | `claim` |
| POST | `/conversations/{conversation_id}/release` | autenticado; service exige Owner ou atribuído | `release` |
| POST | `/conversations/{conversation_id}/resume-ai` | autenticado; service exige Owner ou atribuído | `resume_ai` |
| POST | `/conversations/{conversation_id}/close` | autenticado | `close` |
| POST | `/conversations/{conversation_id}/reopen` | Owner | `reopen` |
| POST | `/conversations/{conversation_id}/reset-memory` | Owner | `reset_memory` |

### scheduling (`app/scheduling/router.py`)

| Método | Rota | Permissão | Função |
|---|---|---|---|
| GET | `/scheduling/services` | autenticado | `list_schedulable_services` |
| GET | `/scheduling/professionals?include_inactive=` | autenticado | `list_professionals` |
| POST | `/scheduling/professionals` | Owner | `create_professional` (201) |
| PATCH | `/scheduling/professionals/{professional_id}` | Owner | `update_professional` |
| PUT | `/scheduling/professionals/{professional_id}/services` | Owner | `replace_professional_services` |
| PUT | `/scheduling/professionals/{professional_id}/availability` | Owner | `replace_professional_availability` |
| GET | `/scheduling/availability-blocks?professional_id=&starts_from=&ends_until=` | autenticado | `list_availability_blocks` |
| POST | `/scheduling/availability-blocks` | Owner | `create_availability_block` (201) |
| DELETE | `/scheduling/availability-blocks/{block_id}` | Owner | `delete_availability_block` (204) |
| GET | `/scheduling/slots?service_id=&target_date=&professional_id=&limit=` | autenticado | `list_slots` |
| GET | `/scheduling/appointments?starts_from=&starts_until=&professional_id=&status=` | autenticado | `list_appointments` |
| POST | `/scheduling/appointments` | autenticado (Owner ou Operator) | `create_manual_appointment` (201) |
| GET | `/scheduling/appointments/{appointment_id}` | autenticado | `get_appointment` |
| POST | `/scheduling/appointments/{appointment_id}/cancel` | autenticado | `cancel_appointment` |
| DELETE | `/scheduling/appointments/{appointment_id}` | Owner | `delete_appointment` (204; só `cancelled`). Não consta em API.md |

## 5. Tabelas → modelo → migration de origem

| Tabela | Classe (arquivo) | Criada em |
|---|---|---|
| `companies` | `Company` (`companies/models.py`) | `50cacaa28acc` |
| `users` | `User` (`companies/models.py`) | `50cacaa28acc` |
| `invitations` | `Invitation` (`companies/models.py`) | `834da0591610` |
| `company_profiles` | `CompanyProfile` (`companies/models.py`, 1:1 com Company) | `b141b129d766` |
| `password_reset_tokens` | `PasswordResetToken` (`auth/models.py`) | `c7a5f10d92e4` |
| `channels` | `Channel` (`channels/models.py`) | `bae514ece66e` |
| `channel_events` | `ChannelEvent` (`channels/models.py`) | `d47b8e2f5a30` |
| `channel_account_events` | `ChannelAccountEvent` (`channels/models.py`) | `f04a8c2e71b3` |
| `agents` | `Agent` (`agents/models.py`) | `6d4e8a91f2b7` |
| `agent_change_requests` | `AgentChangeRequest` (`agents/models.py`) | `b3197f4ac825` |
| `knowledge_bases` | `KnowledgeBase` (`knowledge/models.py`) | `d91b4a2e6c30` |
| `agent_knowledge_bases` | `Table` (`knowledge/models.py`) | `d91b4a2e6c30` |
| `knowledge` | `Knowledge` (`knowledge/models.py`) | `e42c7d8f1a65` |
| `customer_policies` | `CustomerPolicy` (substitui `company_rules`, removida em `68a3dc740060`) | `b141b129d766` |
| `frequently_asked_questions` | `FrequentlyAskedQuestion` | `e42c7d8f1a65` |
| `catalog_items` | `CatalogItem` | `f36a9b0c2d74` |
| `product_details` | `ProductDetails` | `f36a9b0c2d74` |
| `service_details` | `ServiceDetails` | `f36a9b0c2d74` |
| `structured_knowledge_embeddings` | `StructuredKnowledgeEmbedding` (`id` próprio e `knowledge_id` nullable desde `b141b129d766`) | `f9b1c3d4e5a6` |
| `knowledge_onboarding_templates` | `KnowledgeOnboardingTemplate` (sem uso no código) | `c6d8f2a1b9e4` |
| `knowledge_onboarding_runs` | `KnowledgeOnboardingRun` | `c6d8f2a1b9e4` |
| `knowledge_onboarding_publications` | `KnowledgeOnboardingPublication` | `c6d8f2a1b9e4` |
| `documents` | `Document` (`documents/models.py`) | `a82d6c4e19f0` |
| `document_processing_results` | `DocumentProcessingResult` | `c94e7b12ad30` |
| `document_chunks` | `DocumentChunk` (Vector 768, HNSW) | `d15f8a63bc42` |
| `customers` | `Customer` (`conversations/models.py`) | `e61c4b7a930d` |
| `conversations` | `Conversation` | `e61c4b7a930d` |
| `messages` | `Message` (sem `company_id`) | `e61c4b7a930d` |
| `conversation_jobs` | `ConversationJob` | `b73e1a9c4f20` |
| `ai_usage_records` | `AIUsageRecord` (`ai/models.py`) | `a19c7e4b2d60` |
| `scheduling_professionals` | `Professional` (`scheduling/models.py`) | `a47d9c2e6b10` |
| `scheduling_professional_services` | `ProfessionalService` | `a47d9c2e6b10` |
| `scheduling_availability_rules` | `AvailabilityRule` | `a47d9c2e6b10` |
| `scheduling_availability_blocks` | `AvailabilityBlock` | `a47d9c2e6b10` |
| `appointments` | `Appointment` (exclusion constraint GiST) | `a47d9c2e6b10` |
| `appointment_items` | `AppointmentItem` | `a47d9c2e6b10` |
| `appointment_drafts` | `AppointmentDraft` (V1) | `a47d9c2e6b10` |
| `scheduling_agent_sessions` | `SchedulingAgentSession` (V2) | `a8d2f4b9c701` |

Extensões exigidas: `vector` (criada em `d15f8a63bc42`) e `btree_gist`
(criada em `a47d9c2e6b10`). A cadeia completa de migrations está em
[TECNICO.md](TECNICO.md#migrations).

## 6. Variáveis de ambiente → quem consome

Inventário completo e comentado: `.env.example`. Campos em
`app/core/config.py` (`Settings`). Abaixo, onde cada grupo é lido.

| Grupo | Variáveis | Lido em |
| Reindexação | `STRUCTURED_INDEX_AUTO_ENABLED`, `STRUCTURED_INDEX_QUEUED_GRACE_SECONDS`, `STRUCTURED_INDEX_INDEXING_STALE_SECONDS` | `knowledge/structured_indexing.py`, `knowledge/service.py` |
|---|---|---|
| App | `APP_ENV`, `APP_DEBUG`, `CORS_ALLOWED_ORIGINS`, `FRONTEND_URL`, `PLAN_LIMITS_ENABLED` | `main.py`, `channels/router.py`, `auth/service.py`, `companies/service.py`, `agents/service.py`, `channels/service.py`, `conversations/outbox.py` (`app_env`) |
| Banco | `DATABASE_URL`, `DATABASE_URL_TEST` | `core/database.py`, `migrations/env.py`, `tests/conftest.py` |
| Redis | `REDIS_URL`, `UPSTASH_REDIS_URL` | `workers/broker.py` (`effective_redis_url`) |
| Auth | `JWT_*`, `PASSWORD_RESET_EXPIRE_MINUTES`, `INVITATION_EXPIRE_HOURS` | `core/security.py`, `auth/service.py`, `companies/service.py` |
| E-mail | `RESEND_API_KEY`, `EMAIL_FROM` | `core/email.py` |
| IA | `AI_PROVIDER`, `OLLAMA_*`, `AI_RETRIEVAL_*`, `AI_STRUCTURED_MAX_ITEMS`, `AI_CONTEXT_MAX_CHARACTERS`, `AI_ANSWER_MAX_CHARACTERS`, `EMBEDDING_DIMENSIONS`, `EMBEDDING_BATCH_SIZE` | `ai/provider.py`, `ai/engine.py`, `ai/retrieval.py`, `documents/indexing.py`, `knowledge/structured_indexing.py` |
| Intenção | `INTENT_CLASSIFIER_*`, `INTENT_EMBEDDINGS_*`, `INTENT_DECISION_*` | `agent_runtime/intent_classifier.py`, `agent_runtime/intent_embeddings.py`, `ai/provider.py` |
| Roteador | `AGENT_ROUTER`, `AGENT_ROUTER_*` | `agent_runtime/planner.py`, `agent_runtime/runtime.py`, `ai/provider.py` (`build_router_provider`) |
| Agenda | `APPOINTMENT_EXTRACTOR_*`, `SCHEDULING_ENGINE_VERSION`, `SCHEDULING_AGENT_V2_*` | `scheduling/extractor.py`, `agent_runtime/scheduling.py`, `scheduling/agent_v2/sessions.py`, `ai/provider.py` |
| Conversas | `CONVERSATION_MESSAGE_MAX_CHARACTERS`, `AI_CONVERSATION_HISTORY_MAX_MESSAGES`, `AI_CONVERSATION_PROCESSING_LEASE_SECONDS`, `CONVERSATION_OUTBOX_*`, `CHANNEL_DELIVERY_MODE` | `conversations/service.py`, `conversations/pipeline.py`, `conversations/outbox.py` |
| Documentos | `DOCUMENT_*` | `documents/service.py`, `documents/processing.py`, `documents/indexing.py` |
| Zernio | `ZERNIO_*` | `channels/webhook_router.py`, `channels/connections.py`, `conversations/outbox.py`, `channels/adapters/zernio_*.py` |

Declaradas em `Settings` mas sem leitura em `app/` hoje: `AI_API_KEY`,
`AI_MODEL`, `S3_*`, `EMAIL_REPLY_TO`, `RESEND_WEBHOOK_SECRET`,
`CONVERSATION_RETENTION_DAYS`, `SCHEDULING_AGENT_V2_MAX_TURNS`.

## 7. Workers e quem enfileira

Actors em `app/workers/tasks.py`, todos com `max_retries=0` (retentativa é
responsabilidade do outbox, não do Dramatiq).

| Actor | Função executada | Enfileirado por |
|---|---|---|
| `process_document` | `documents/processing.process_document_by_id` | `documents/service.dispatch_processing` (rota `/reprocess`) |
| `index_document` | `documents/indexing.index_document_by_id` | `documents/service.dispatch_indexing` (rota `/index`) |
| `process_conversation_job` | `conversations/outbox.execute_job_by_id` | `channels/webhook_router._dispatch_processing`; `conversations/router.authorize_outbox_delivery`; `conversations/outbox._dispatch_automatic_delivery` (só `zernio_auto`) |
| `drain_conversation_outbox` | `conversations/outbox.drain_due_jobs` | ninguém no repositório (precisa de agendador externo) |
| `reconcile_channel_delivery_events` | `channels/gateway.reconcile_pending_delivery_events` | ninguém no repositório (a reconciliação também roda inline após cada entrega) |
| `index_structured_knowledge_base` | `knowledge/structured_indexing.index_structured_knowledge_base_by_id` (+ varredura de órfãos ao fim) | `core/database.get_db` (`enqueue_pending_reindex`) após requisição sem exceção; reenvio pelo próprio job e pela recuperação |
| `reconcile_structured_indexes` | `knowledge/structured_indexing.reconcile_structured_indexes` | middleware `StructuredIndexRecovery` no boot do worker; cron externo opcional |

## 8. Scripts (`scripts/`)

| Script | Para quê | Toca |
|---|---|---|
| `debug_agent_message.py --message [--planner]` | mostra intenção determinística, decisão do planner (com `AGENT_ROUTER=llm` ou `--planner`), flags de agenda, resposta instantânea, fontes de `search_knowledge`, catálogo consultado e blocos do system; não chama o modelo principal | leitura; chama embeddings e, com planner, o provedor do roteador |
| `evaluate_router.py [--json] [--check] [--group] [--id] [--provider fake]` | roda `evaluations/router_cases.json` contra o planner (`AGENT_ROUTER_*`); acurácia (geral, 50 convertidas, com estado, por grupo), p50/p95 e fallback; `--check` sai com 1 fora da meta | nada no banco |
| `evaluate_intents.py` | roda `evaluations/intent_cases_50.json` contra `classify_intent_decision` (sem LLM); sai com 1 se falhar | nada no banco |
| `index_structured_knowledge.py [--base]` | reconstrói embeddings estruturados da Base principal (ou da ativa mais recente; `--base` escolhe) | `structured_knowledge_embeddings`, `knowledge_bases.structured_index_*` |
| `ollama_smoke.py` | testa embed e chat do `OllamaProvider` | nada no banco |
| `seed_barbershop_knowledge_demo.py` | base "Barbearia Vintage Demo" (principal se faltar): Perfil, políticas, FAQ, serviços, produtos, profissionais Ana/Rafael e grade semanal; associa a todos os Agents | `company_profiles`, knowledge, scheduling, `agent_knowledge_bases` |
| `seed_scheduling_demo.py` | base "Agenda Demo GuildBox" com 3 serviços e profissionais | knowledge, scheduling |

Todos localizam a Company pelo e-mail de um usuário (`--email`, padrão
`ciro@ciro.com`). Alvos `make` correspondentes estão no `Makefile` da raiz.

## 9. Testes → cobertura

Infra: `tests/conftest.py` carrega `backend/.env`, exige `DATABASE_URL_TEST`
diferente de `DATABASE_URL`, força `APP_ENV=test`, fixa as variáveis de
roteamento/provedores/entrega (`PINNED_TEST_ENVIRONMENT`), bloqueia a rede do
`OllamaProvider`, troca os provedores de embedding por um fake determinístico
(exceto marker `real_embedding_contract`) e faz `TRUNCATE companies CASCADE`
antes de cada teste (exceto marker `no_db`).

| Arquivo | Cobre |
|---|---|
| `test_conftest_isolation.py` | suíte sem rede e independente do `.env` |
| `test_health.py` | `/health` e CORS |
| `test_auth.py` | signup, login, `/me`, um Owner por Company |
| `test_password_reset.py` | fluxo de reset, hash do token, revogação de sessão |
| `test_companies.py` | empresa, convites ponta a ponta, remoção de membros, permissões |
| `test_channels.py` | CRUD de canais, limites, Connect flow, health, disconnect, callback |
| `test_zernio_connections.py` | adapter de profiles/connect/health/disconnect sem rede |
| `test_zernio_webhook.py` | HMAC, replay, limite de corpo, ciclo de conta, worker pós-ACK |
| `test_zernio_adapter.py` | parsing de payloads, dedupe, tenant por conta vinculada |
| `test_zernio_delivery.py` | payload de envio e classificação de falhas |
| `test_agents.py` | CRUD, ativação única por canal, troca de canal, permissões, comportamento, Base principal padrão, `apply_onboarding_run_id` |
| `test_agent_change_requests.py` | propostas Operator → Owner, staleness, uma pendente por Agent |
| `test_agent_intent_classifier.py` | roteador determinístico, embeddings, LLM pequeno, fallbacks |
| `test_intent_evaluation_cases.py` | os 50 casos versionados continuam passando |
| `test_ai_instant_responses.py` | respostas sociais sem LLM |
| `test_ai_provider.py` | `OllamaProvider` (headers, endpoints, dimensões) |
| `test_ai_playground.py` | preferência por estruturado, FAQ forte, fallback vetorial |
| `test_knowledge_bases.py` | bases, associação com Agents, bloqueio de arquivamento, Base principal |
| `test_structured_knowledge.py` | políticas e FAQ, `content_version`, validações, Perfil no índice e no retrieval |
| `test_knowledge_policies.py` | CRUD de políticas, ordenação, isolamento, rotas `/rules` removidas |
| `test_company_profile.py` | Perfil da Empresa: leitura, PUT, completude, isolamento |
| `test_company_readiness.py` | prontidão: passos, pesos, atenção, isolamento |
| `test_structured_index_job.py` | reindexação automática por job e recuperação de órfãos (E4) |
| `test_schema_0007.py` | colunas de erro e fila da indexação |
| `test_knowledge_onboarding_api.py` | runs da Company, rascunho único, revisões, publicação na Base principal, merge do Perfil, v1 bloqueado |
| `test_agent_suggestions.py` | sugestões a partir do Perfil |
| `test_schema_0004.py` | colunas e índice de rascunho único |
| `test_migration_0004.py` | rascunhos legados arquivados antes do índice (marker `migration`) |
| `test_schema_0003.py` | schema aditivo da 0003 |
| `test_migration_0003.py` | migração de dados pré-A → A → B → head (marker `migration`) |
| `test_seed_scripts.py` | seed da barbearia com Perfil e políticas |
| `test_catalog_knowledge.py` | produtos e serviços, preço, nome único, Operator só leitura |
| `test_knowledge_onboarding.py` | templates v1/v2, validação de `target`, preview por destino (`no_db`) |
| `test_documents.py` | upload, limites, zip-bomb, processamento, preview, reprocesso, storage |
| `test_vector_retrieval.py` | indexação, HNSW, retrieval por base do Agent, dimensão inválida |
| `test_conversations.py` | ingestão idempotente, estados, handoff, resposta humana, outbox |
| `test_conversation_pipeline.py` | pipeline completo, agenda V1, oferta humana, lease, dead-letter, entrega |
| `test_scheduling.py` | slots, bloqueios, idempotência, sobreposição, comando do Agent |
| `test_scheduling_api.py` | contrato HTTP administrativo da agenda |
| `test_scheduling_core_units.py` | parser, policy, slots, resolver, respostas, drafts (V1) |
| `test_scheduling_extractor.py` | extractor opcional por LLM |
| `test_scheduling_agent_v2.py` | núcleo do especialista V2 e adapter GuildBox |
| `test_scheduling_agent_v2_runtime.py` | capability V2 no runtime: sessão, slots, confirmação, cancelamento |

Estado da suíte no HEAD atual está registrado em
[TECNICO.md](TECNICO.md#estado-da-suíte-e-do-lint).

## 10. Onde mexer quando…

| Preciso… | Vá para |
|---|---|
| adicionar uma rota a um módulo existente | `app/<modulo>/router.py` + `schemas.py` + `service.py`; atualizar `docs/API.md` |
| criar um módulo novo | pasta em `app/`, uma linha em `app/api/router.py`, import em `migrations/env.py` |
| mudar uma regra de papel (Owner/Operator) | `app/api/deps.py` (dependências) ou o `service.py` do módulo (regras finas) |
| mudar como o tenant é resolvido | `app/api/deps.py:get_current_company`; webhooks: `channels/adapters/zernio.py:resolve_linked_account` |
| alterar schema | `app/<modulo>/models.py` + `alembic revision --autogenerate` em `migrations/versions/` |
| adicionar uma variável de ambiente | `app/core/config.py` + `.env.example` + Compose se for do ambiente local |
| mudar o que a IA recebe no prompt | `app/ai/context_builder.py` (orçamentos, `behavior_lines`, filtro do Perfil) e `app/ai/retrieval.py` (evidência) |
| mudar campos do Perfil da Empresa | `app/companies/profile.py` (`PROFILE_FIELDS`, seções) + `companies/schemas.py` + migration |
| mudar quando a IA chama humano | `app/ai/validator.py`; aceite/recusa da oferta em `conversations/pipeline.py` |
| mudar classificação de intenção | `agent_runtime/intents.py` (regex), `intent_classifier.py` (políticas e calibração), `intent_embeddings.py` (exemplos); rodar `make local-eval-intents` |
| mexer no fluxo de agenda por conversa | V1: `scheduling/conversation.py` e vizinhos; V2: `agent_runtime/scheduling.py` + `scheduling/agent_v2/` |
| mexer no cálculo de slots ou na criação de reserva | `scheduling/service.py` (`list_available_slots`, `create_confirmed_appointment`) |
| mudar entrega por canal, retry ou dead-letter | `conversations/outbox.py`; adapter Zernio em `channels/adapters/zernio_delivery.py` |
| mudar o webhook da Zernio | `channels/webhook_router.py` (fronteira HTTP) e `channels/adapters/zernio.py` (parsing) |
| mudar o Connect flow Zernio | `channels/connections.py` + `channels/adapters/zernio_connections.py` |
| mudar parsing/limites de CSV/XLSX | `documents/parser.py`, `documents/service.py` (validação de upload) |
| mudar chunking ou embeddings de documentos | `documents/chunking.py`, `documents/indexing.py` |
| mudar embeddings de políticas/FAQ/catálogo/Perfil | `knowledge/structured_indexing.py` |
| mudar perguntas do onboarding | `knowledge/onboarding_templates/default_business_v2.json` (cada pergunta com `target`); roteamento em `knowledge/onboarding.py` |
| adicionar um worker | actor em `workers/tasks.py` + `.send()` no ponto de disparo |
| diagnosticar uma frase real do Instagram | `make local-debug-agent-message MESSAGE='...'` |
