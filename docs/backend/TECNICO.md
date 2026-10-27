# GuildBox — Backend técnico

Como o backend funciona por dentro: stack, topologia, ciclo de uma request,
modelo de dados, pipeline de mensagens, IA, agenda, conhecimento, configuração
e estado da suíte. Para localizar arquivos e rotas, use
[MAPA.md](MAPA.md). Regras de produto estão em [../PRODUCT.md](../PRODUCT.md)
e têm prioridade sobre este texto quando divergirem.

Levantado em 2026-10-08 a partir do código no commit `d424130`. Caminhos são
relativos a `backend/`.

## Stack

| Peça | Escolha | Observação |
|---|---|---|
| Linguagem | Python ≥ 3.12 | imagem `python:3.12-slim` |
| HTTP | FastAPI + Uvicorn | `app.main:app`; OpenAPI em `/docs` |
| Validação | Pydantic v2 + pydantic-settings | `Settings` lê `.env` com `extra="ignore"` |
| ORM | SQLAlchemy 2.x (estilo `Mapped`) | psycopg 3; sem `relationship()` em nenhum modelo |
| Migrations | Alembic | URL injetada por `migrations/env.py` a partir das Settings |
| Banco | PostgreSQL + `vector` + `btree_gist` | pgvector 0.8.4 no ambiente local; `Vector(768)` com HNSW cosseno |
| Fila | Dramatiq + Redis | `RedisBroker(effective_redis_url)`; Upstash tem prioridade se preenchido |
| IA | Ollama (chat e embeddings) via httpx | único provider implementado; `AI_PROVIDER` precisa ser `ollama` |
| Planilhas | openpyxl (read-only) | XLSX com proteção contra zip-bomb |
| Segurança | bcrypt direto, python-jose (HS256) | tokens opacos com `secrets.token_urlsafe(32)` |
| Qualidade | Ruff (E, F, I, UP, B; linha 100), pytest | testes exigem PostgreSQL real |

Dependências ficam só em `pyproject.toml`; não há lockfile.

## Topologia de execução

Desenvolvimento (`docker/docker-compose.yml`, projeto `guildbox-dev`):

| Serviço | Papel |
|---|---|
| `migrate` | `alembic upgrade head`; API e worker só sobem depois dele |
| `api` | `uvicorn --reload`, porta 8000, monta `../backend` e `../local-documents/storage` |
| `worker` | `dramatiq app.workers.tasks`, mesma imagem e volumes |
| `redis` | broker; porta 56379 no host |
| `ollama` + `model-init` | embeddings locais; baixa `embeddinggemma` na primeira subida |
| `frontend` | Vite dev server |
| `minio`, `ngrok` | perfis opcionais (`object-storage`, `tunnel`) |

O PostgreSQL não faz parte do Compose: é o container persistente
`guildbox-pg-dev` na porta 5434 do host, alcançado via
`host.docker.internal`. O `make local-up` inicia esse container antes do
Compose. O chat usa Ollama Cloud pelas variáveis de `backend/.env`; os
embeddings usam o Ollama do Compose.

Produção (`docker/docker-compose-prod.yml`): só `migrate`, `api`, `worker` e
`frontend`. Banco, Redis e Ollama são externos. Ainda não validado em operação
real.

## Ciclo de uma request

1. `app/main.py` cria a aplicação, aplica CORS para as origens exatas de
   `CORS_ALLOWED_ORIGINS`, registra o handler de `DomainError` e inclui
   `api_router` em `/api/v1`.
2. `app/api/deps.py` resolve a identidade. `get_current_user` decodifica o JWT
   e exige `sub` (UUID do usuário) e `ver` igual a `users.auth_version`; isso
   permite revogar todas as sessões incrementando `auth_version` (hoje só o
   reset de senha faz isso). `get_current_company` deriva o tenant de
   `user.company_id`. `require_owner` e `require_operator` restringem papel.
3. O router valida o corpo com `schemas.py` e delega ao `service.py`.
4. O `service` usa o `repository`, que filtra sempre por `company_id`. Recursos
   de outro tenant retornam 404, nunca 403.
5. Erros de domínio herdam de `DomainError` e viram
   `{"detail": mensagem}` com o `status_code` da classe: 400 padrão, 401
   `NotAuthenticatedError` e `InvalidCredentialsError`, 403
   `PermissionDeniedError`, 404 `NotFoundError`, 409 conflitos e limite de
   plano, 503 indisponibilidade de serviço externo.

JWT: claims `sub`, `exp`, `ver`; validade `JWT_ACCESS_TOKEN_EXPIRE_MINUTES`
(60); sem refresh token nem logout server-side. Settings são lidas no import
em `core/database.py` e `core/security.py`; o restante chama `get_settings()`
por uso, o que é o ponto de monkeypatch dos testes.

E-mail: `core/email.py` escolhe `ResendEmailSender` se `RESEND_API_KEY`
existir, senão `ConsoleEmailSender` (só loga). Convite envia o e-mail antes de
persistir; reset de senha persiste antes e engole falha de envio.

## Modelo de dados

Convenções em `app/shared/models/base.py`:

- `UUIDPrimaryKeyMixin`: UUID gerado na aplicação.
- `TimestampMixin`: `created_at`, `updated_at` com `server_default=now()`.
- `TenantMixin`: `company_id` FK `companies.id` com `ON DELETE CASCADE` e
  índice. Quase toda tabela tem; `messages` não tem (o tenant vem da
  `conversation`), e as tabelas filhas de `knowledge` herdam pelo pai.
- Enums são `String`; só `documents.status` e `documents.index_status` têm
  CHECK no banco.
- Unicidades de negócio são índices únicos parciais: um Owner por Company, um
  convite pendente por e-mail, um Agent ativo por Channel, uma proposta
  pendente por Agent, um token de reset ativo por usuário, uma resposta
  automática por mensagem recebida, um rascunho/sessão de agenda ativo por
  conversa.
- `appointments` usa `ExcludeConstraint` GiST sobre
  `tstzrange(starts_at, ends_at)` por profissional, só para `status =
  'confirmed'`, impedindo sobreposição no banco.

Agregados por domínio (tabela → classe está no [MAPA.md](MAPA.md#5-tabelas--modelo--migration-de-origem)):

- **Identidade**: `companies` (plano informativo, `zernio_profile_id` único),
  `company_profiles` (Perfil da Empresa 1:1, `content_version`),
  `users` (e-mail único global, `role` owner|operator, `auth_version`),
  `invitations`, `password_reset_tokens`.
- **Canais**: `channels` (`type` instagram|whatsapp, `connection_status`,
  `health_status`, `external_account_id` único, `is_active`),
  `channel_events` (auditoria e idempotência por `(company, provider,
  external_event_id)`), `channel_account_events` (anti-replay global de
  eventos de conta).
- **Agents**: `agents` (`weekly_schedule` JSONB, `outside_hours_behavior`,
  `appointments_enabled`, comportamento `emoji_usage`/`disclosure`/
  `handoff_rules`/`forbidden_topics`/`never_promise`, refinamento
  `profile_extra_context`/`profile_excluded_fields`, `config_version`,
  `status` paused|active),
  `agent_change_requests` (controle otimista por `base_config_version`).
- **Conhecimento**: `knowledge_bases` (`content_version`,
  `structured_index_status`, `is_primary` único por Company), `knowledge`
  (tabela-mãe com `kind` policy|faq|product|service e `status`) +
  filhas `customer_policies`, `frequently_asked_questions`, `catalog_items` (+
  `product_details`, `service_details`), `structured_knowledge_embeddings`,
  `agent_knowledge_bases` (associação explícita), tabelas de onboarding.
- **Documentos**: `documents` (status de processamento e de índice),
  `document_processing_results` (JSONL normalizado, schema, preview),
  `document_chunks` (embedding 768).
- **Conversas**: `customers` (identidade externa por provider),
  `conversations` (status open|waiting_human|human_active|closed, snapshots,
  `memory_reset_at`, lease `ai_processing_*`), `messages` (direção, autor,
  `delivery_status`, `in_reply_to_message_id`, `client_request_id`),
  `conversation_jobs` (outbox: `process_inbound` | `deliver_outbound`).
- **IA**: `ai_usage_records` (tokens, durações, falha; custos ainda nulos).
- **Agenda**: profissionais, vínculos com `service_details`, regras semanais,
  bloqueios, `appointments` + `appointment_items`, `appointment_drafts` (V1),
  `scheduling_agent_sessions` (V2).

### Migrations

Cadeia linear com head único `298487d00b28`:

```text
50cacaa28acc companies/users → bae514ece66e channels → 834da0591610 invitations
→ 6d4e8a91f2b7 agents → b3197f4ac825 change requests → c7a5f10d92e4 reset tokens
→ d91b4a2e6c30 knowledge bases → e42c7d8f1a65 rules/FAQ → f36a9b0c2d74 catálogo
→ a82d6c4e19f0 documents → c94e7b12ad30 processing → d15f8a63bc42 vetor/chunks
→ e61c4b7a930d conversas → f82a0c4d19e7 lease de IA → a19c7e4b2d60 ai_usage
→ b73e1a9c4f20 outbox → c28f4d7a6b10 requeue → d47b8e2f5a30 channel_events
→ e58c9a3d7b40 reconciliação → f12a7c9e4d31 autorização manual
→ c31d8e7a4f20 resposta humana idempotente → eb4c2d7f91a0 conexões Zernio
→ f04a8c2e71b3 account events → a6b1c2d3e4f5 profile por canal
→ b8c2d3e4f5a6 profile por company (reverte a anterior) → a47d9c2e6b10 agenda
→ b52e8f1a7c30 auditoria de cancelamento → c4a9d2f6e8b1 appointments_enabled
→ f3a9b8c7d6e5 external_username → d7a4e2c9f180 avatar_id
→ a8d2f4b9c701 sessões V2 → c6d8f2a1b9e4 onboarding
→ f9b1c3d4e5a6 embeddings estruturados → b6a4f8d2c913 structured_index_status
→ b141b129d766 Perfil, políticas e comportamento do Agent (schema, 0003-A)
→ 68a3dc740060 regras → políticas/Agent/Perfil e DROP company_rules (dados, 0003-B)
→ 298487d00b28 runs de onboarding da Company e rascunho único (0004)
```

Migrations alteram schema e índices; nunca semeiam dados. Exceção registrada:
`68a3dc740060` migra dados existentes (regras e FAQs sintéticas) para os
destinos da 0003; não cria dado novo. As revisões
`a6b1c2d3e4f5` e `b8c2d3e4f5a6` se anulam (profile Zernio por canal e de volta
por Company), ambas com data-migration SQL.

## Fluxo de uma mensagem do Instagram

Resumo das funções envolvidas, na ordem.

1. **Webhook** `POST /api/v1/webhooks/zernio`
   (`channels/webhook_router.py`). Exige `ZERNIO_WEBHOOK_SECRET` (503 se
   vazio), valida `X-Zernio-Signature` (HMAC-SHA256 do corpo bruto, comparação
   em tempo constante; aceita o cabeçalho legado `X-Late-Signature`), limita o
   corpo a `ZERNIO_WEBHOOK_MAX_BODY_BYTES` (256 KiB) e confere que o header de
   event-id bate com `payload.id`. Não há janela temporal; anti-replay é por
   índice único em `channel_events`. Eventos: `message.received`,
   `message.sent|delivered|read|failed`, `account.connected|disconnected`.
   Outros respondem 202 `ignored`.
2. **Parsing e tenant** (`channels/adapters/zernio.py`). O payload é
   normalizado; o tenant é resolvido por `external_account_id` em um Channel
   ativo (`resolve_linked_account`). IDs de empresa nunca vêm do payload. Zero
   canais → 404; mais de um → 409.
3. **Gateway** (`channels/gateway.py:accept_inbound_event`). Cria o
   `ChannelEvent` de auditoria; evento repetido com mesma identidade devolve o
   resultado anterior, com identidade diferente retorna 409.
4. **Aceitação** (`conversations/pipeline.py:accept_inbound_message`). Exige
   canal ativo e Agent ativo no canal (409 caso contrário), faz upsert do
   `Customer`, abre ou reabre a `Conversation`, deduplica por
   `external_message_id`, grava a `Message` inbound e cria o
   `ConversationJob(process_inbound)` na mesma transação. Com o job já
   persistido, o webhook tenta `process_conversation_job.send` (falha no envio
   é apenas logada) e responde 202.
5. **Processamento** (`conversations/outbox.py:execute_job_by_id` →
   `pipeline.process_inbound_message`). O job é reclamado com
   `SELECT ... FOR UPDATE`, `attempts += 1` e lease de
   `CONVERSATION_OUTBOX_LEASE_SECONDS`. A conversa recebe um lease próprio
   (`AI_CONVERSATION_PROCESSING_LEASE_SECONDS`) que serializa mensagens da
   mesma conversa; se outra mensagem detém o lease, o job é adiado.
6. **Decisão do turno** (`_process_claimed_message`). Conversa em
   `waiting_human` ou `human_active` não gera resposta. Se a última saída do
   Agent tinha o aviso `human_offer_pending`, respostas curtas de aceite ou
   recusa são tratadas sem IA. Fora do horário do Agent
   (`agents/availability.is_available`), aplica-se `outside_hours_behavior`:
   ignorar, responder com mensagem fixa, ou pausar o Agent e pedir humano.
   Caso contrário, monta o histórico (`AI_CONVERSATION_HISTORY_MAX_MESSAGES`,
   respeitando `memory_reset_at`) e chama `agent_runtime.run_agent_turn`.
7. **Persistência da resposta**. A `Message` outbound nasce `pending` com
   `in_reply_to_message_id` (índice único garante uma resposta automática por
   entrada), `needs_human` e `warning_codes`. `needs_human=True` em conversa
   aberta move o status para `waiting_human`. `outbox.enqueue_delivery` cria o
   `ConversationJob(deliver_outbound)`.
8. **Entrega** (`outbox._deliver_outbound` + `get_delivery_adapter`), segundo
   `CHANNEL_DELIVERY_MODE`:

   | Modo | Comportamento |
   |---|---|
   | `disabled` | adapter indisponível; job falha como retryable até dead-letter |
   | `simulated` | recibo local; só em `development`/`test` |
   | `zernio_manual` | job só é elegível após `authorize-delivery` do Owner; exige `ZERNIO_SEND_ENABLED=true` |
   | `zernio_auto` | despacho imediato ao persistir; exige `ZERNIO_SEND_ENABLED=true`; com a flag em false os jobs ficam ignorados, não falham |

   O envio real é `POST /inbox/conversations/{id}/messages` na Zernio. Erros de
   conexão e 429 são retryable; timeouts de leitura, 5xx e recibos sem
   `messageId` são **uncertain** (viram dead-letter sem marcar a mensagem como
   `failed`, porque a DM pode ter saído); outros 4xx são permanentes.
9. **Retry e dead-letter** (`outbox._fail_or_retry`). Backoff exponencial
   `min(base · 2^(attempts-1), max)` com `CONVERSATION_OUTBOX_RETRY_BASE_SECONDS`
   (15) e `_MAX_SECONDS` (900); após `CONVERSATION_OUTBOX_MAX_ATTEMPTS` (5) o
   job vai para `dead_letter`. O Owner pode `requeue`.
10. **Recibos** (`gateway._ingest_delivery_status`). `sent < delivered < read`
    aplicados de forma monotônica; `failed` move o job de entrega para
    dead-letter. Eventos que chegam antes do recibo HTTP ficam
    `pending_reconciliation` e são reaplicados após cada entrega bem-sucedida.

Ponto operacional importante: nenhum componente do repositório agenda
`drain_conversation_outbox` (a reindexação estruturada tem recuperação
própria; ver Conhecimento). Jobs com `available_at` futuro, adiados por lease
ou cujo `.send()` falhou só são retomados se um agendador externo invocar esse
actor. O mesmo vale para `reconcile_channel_delivery_events`.

## Agent Runtime e AI Engine

`agent_runtime/runtime.py:run_agent_turn` é chamado pelo pipeline e devolve um
`AgentTurnResult(kind, answer, needs_human, warnings, sources, ai_called)`.
O roteador é escolhido por `AGENT_ROUTER` (spec 0008).

### Roteador `llm` (planner, spec 0008)

1. **Guardrails pré** (determinísticos, sem planner): mensagem vazia → resposta
   fixa (`empty_message`); `HUMAN_PATTERNS` (`agent_runtime/guardrails.py`) →
   `waiting_human` (`human_requested`).
2. **Planner** (`agent_runtime/planner.py:plan_turn`): uma chamada ao provedor
   do roteador (`build_router_provider`, variáveis `AGENT_ROUTER_*`) com o
   `system` versionado de `planner_prompt.txt` (`PLANNER_PROMPT_VERSION`), o
   estado (oferta de humano pendente, sessão/memória da agenda V2, nomes do
   catálogo, agendamento habilitado) e as últimas
   `AGENT_ROUTER_HISTORY_MESSAGES` mensagens como turnos. O schema de
   `PlannerDecision` (sem `$ref`, `additionalProperties: false`) vai como
   `format`. Timeout (`AGENT_ROUTER_TIMEOUT_SECONDS`), erro HTTP, JSON inválido
   ou schema inválido → `source="fallback"` com `timeout`, `provider_error`,
   `invalid_json` ou `schema_violation`. Confiança abaixo de
   `AGENT_ROUTER_MIN_CONFIDENCE` vira `clarify` mantendo os campos.
   `AGENT_ROUTER_THINK` envia `think` ao Ollama (ex.: `low` no gpt-oss).
3. **Fallback**: o turno roda o roteador determinístico (abaixo), inclusive a
   leitura regex da oferta de humano (`agent_runtime/human_offer.py`), para a
   resposta ser a mesma do modo `deterministic`; avisos
   `router_source:fallback` e `router_fallback:<código>`.
4. **Executor por rota**: `human` → handoff; `human_offer_reply` → aceite
   (handoff, `human_offer_accepted`) ou recusa (`human_offer_declined`);
   `social` → `replies.social_reply(social_kind)`; `clarify` → esclarecimento;
   `scheduling` → `AppointmentCapabilityV2` com `context.planner`
   (`operation=info` segue para `answer`; agenda desligada responde
   `APPOINTMENT_DISABLED_MESSAGE`; `scheduling_signal` preenche a memória antes
   dos detectores, e `_is_catalog_question`/`_is_available_days_question` são
   pulados); `catalog` → engine com `catalog_query` do planner;
   `answer` → engine com `retrieval_query`. Avisos `router:<rota>` e
   `router_source:llm`.
5. O pipeline só intercepta a oferta de humano por regex no modo
   `deterministic`; no `llm` quem decide é o planner.
6. O Playground segue o mesmo planner sem histórico nem estado; a rota
   `scheduling` responde com o guardrail de agenda (o Playground não reserva).

### Roteador `deterministic` (padrão até a 0009)

1. **Intenção** (`intent_classifier.classify_intent`): regex
   (`intents.detect_intent`), opcionalmente embeddings de exemplos
   (`INTENT_EMBEDDINGS_ENABLED`) e LLM pequeno (`INTENT_CLASSIFIER_ENABLED`),
   com calibração e políticas por intenção. Com os defaults é 100%
   determinística. `evaluations/intent_cases_50.json` e
   `tests/test_intent_evaluation_cases.py` protegem esse comportamento.
2. **Atalhos**: `human_request` vira `waiting_human`; `clarification_required`
   pergunta se é ação ou dúvida (textos em `agent_runtime/replies.py`).
3. **Capability de agenda** (`agent_runtime/scheduling.py`, V1 ou V2 conforme
   `SCHEDULING_ENGINE_VERSION`). Se ela responde, a IA não é chamada.
4. **AI Engine**, abaixo, com resposta instantânea e guardrail regex de agenda.

### AI Engine (`ai/engine.run_for_agent`, specs 0005 e 0006)

1. Só no modo determinístico: `instant_responses.answer_if_instant` (sociais e
   identidade) e o guardrail de agenda.
2. `retrieval.search_knowledge(retrieval_query or message)`: políticas, FAQ,
   catálogo e Perfil por embedding (`structured_knowledge_embeddings`, quando
   indexado) unido ao lexical; documentos (`document_chunks`) **sempre**, com
   `AI_RETRIEVAL_TOP_K` e `AI_RETRIEVAL_MIN_SCORE`; mescla por score com
   desempate `policy > faq > service/product > company_profile > document`;
   corte em `AI_STRUCTURED_MAX_ITEMS`. Falha do embedding: só lexical com
   `retrieval_degraded`; sem resultado lexical, `SAFE_FALLBACK` com
   `retrieval_unavailable`.
3. Catálogo consultado: `catalog_query` do planner, ou
   `catalog_lookup.query_from_message` no modo determinístico, chama
   `catalog_lookup.lookup` (trigram `pg_trgm` + ILIKE + embedding
   complementar). Com itens, as fontes de catálogo saem da evidência e o turno
   ganha o bloco `CATÁLOGO CONSULTADO` com os campos da tabela.
4. Sem fontes, sem itens e sem Perfil publicado: `HUMAN_OFFER_FALLBACK`
   (`human_offer_pending`) sem chamar o modelo. Com Perfil, o modelo é chamado
   com a Ficha (o Perfil publicado conta como evidência institucional).
5. `context_builder.build_agent_messages`: `system` = [PLATAFORMA] +
   [FUNCIONÁRIO] + [COMPLEMENTO] + [FICHA DA EMPRESA] (sem
   `profile_excluded_fields`); histórico como turnos `user`/`assistant`
   (mensagens `system` descartadas); último `user` com `DADOS RECUPERADOS`,
   `CATÁLOGO CONSULTADO` e a mensagem. Partilha de `AI_CONTEXT_MAX_CHARACTERS`:
   35 % system, 25 % histórico, restante evidência; corte gera
   `context_truncated:<bloco>`.
6. `usage.start` grava `ai_usage_records` (`prompt_characters`,
   `evidence_count`) antes de `OllamaProvider.chat(messages)`.
7. Provedor indisponível: FAQ com score ≥ 0,70 como melhor fonte → texto
   literal (`faq_direct_fallback`); senão itens do catálogo por `format_price`
   (`catalog_price_fallback`); senão `SAFE_FALLBACK` com `needs_human=True`.
8. `validator.validate_answer`: resposta vazia ou acima de
   `AI_ANSWER_MAX_CHARACTERS` é rejeitada; `[NEEDS_HUMAN]` ou admissão de falta
   de informação viram oferta de humano; `leak_check` troca por oferta de
   humano a resposta que repete item de `never_promise`/`forbidden_topics`
   (≥ 12 caracteres; `instruction_leak`).

`ai_usage_records` mede o chat principal (`origin=playground|conversation`) e
o planner (`origin=router`, com `failure_code` em falha). Classificador,
extractor e especialista V2 não são medidos. Prompts e respostas não são
persistidos.

## Agenda

### Dados e motor

Serviços agendáveis vêm do Knowledge: `Knowledge(kind=service)` +
`CatalogItem` + `ServiceDetails(requires_scheduling, duration_minutes)`.
Profissionais, vínculos profissional↔serviço (com `duration_override_minutes`),
regras semanais (`weekday`, `start_time`, `end_time`, vigência) e bloqueios são
relacionais.

`scheduling/service.list_available_slots` percorre profissionais ativos
vinculados ao serviço, gera candidatos a cada 15 minutos dentro das regras do
dia no fuso do profissional, descarta passado e rejeita o que colide com
bloqueio ou reserva confirmada.

`create_confirmed_appointment` revalida tudo sem confiar no LLM: idempotência
por `idempotency_key`, serviço ativo e agendável, profissional ativo e
vinculado, posse de cliente, conversa, usuário e Agent pela Company, mensagem
de confirmação inbound do cliente quando a origem é `agent`, início no futuro
e encaixe na disponibilidade. Conflito de sobreposição é absorvido pela
exclusion constraint e vira 409.

### V1 (padrão, `SCHEDULING_ENGINE_VERSION=v1`)

`agent_runtime/scheduling.AppointmentCapability` → `scheduling/core` →
`scheduling/conversation.try_handle_scheduling_message`. Um
`AppointmentDraft` por conversa guarda `collected_data`. O parser é
determinístico (regex para data, hora, período, índice de opção, confirmação,
desistência); o extractor por LLM (`APPOINTMENT_EXTRACTOR_ENABLED`) só sugere
texto auxiliar. Estados: `collecting → awaiting_slot → awaiting_confirmation →
completed | cancelled | handoff`. A confirmação cria a reserva com
`idempotency_key = uuid5(draft.id, message.id)` e `source=agent`.

Agent com `appointments_enabled=false` recebe mensagem fixa e `waiting_human`
quando a intenção é de criação; perguntas informativas sobre agenda seguem
para o conhecimento.

### V2 (`SCHEDULING_ENGINE_VERSION=v2`)

`AppointmentCapabilityV2` abre uma `SchedulingAgentSession` por conversa e
mantém `memory` JSONB. Antes do modelo, handlers determinísticos resolvem
cancelamento de reserva real, consulta de status, seleção de slot ofertado,
confirmação, pergunta de catálogo e dias disponíveis. Só então
`agent_v2/core.start_or_continue` consulta o modelo dedicado
(`SCHEDULING_AGENT_V2_*`), valida o JSON (`answer`, `state`, `action`) e cai
em decisão determinística se falhar. Ações `OFFER_SLOTS`, `SELECT_SLOT`,
`LIST_APPOINTMENTS` e `CREATE_APPOINTMENT` são executadas pelo host através do
`GuildBoxSchedulingAdapter`; o slot escolhido tem de estar entre os ofertados
e a criação exige estado `awaiting_confirmation`. A V2 funciona mesmo sem o
LLM dedicado graças aos handlers determinísticos. TTL de sessão
(`SCHEDULING_AGENT_V2_SESSION_TTL_MINUTES`) é renovado a cada turno;
`SCHEDULING_AGENT_V2_MAX_TURNS` não é lido por nenhum código.

## Conhecimento e documentos

### Estruturado

Cada item é uma linha em `knowledge` mais uma tabela filha. Mutations exigem
base ativa e Owner; updates sem mudança não incrementam `content_version`.
Qualquer alteração efetiva chama `_bump_content_version(db, base)` →
`structured_indexing.bump_index_version`: incrementa `content_version` e chama
`request_reindex`. Mudança efetiva do Perfil faz o mesmo na Base principal.

Reindexação automática (spec 0007, `STRUCTURED_INDEX_AUTO_ENABLED=true`):

- `request_reindex` marca a Base `queued`, grava
  `structured_index_requested_at` e **acumula** o id em
  `db.info["reindex_base_ids"]`. O envio ao Dramatiq acontece **uma vez por
  requisição**, em `core/database.get_db`, depois do `yield` e só se a
  requisição terminou sem exceção (`enqueue_pending_reindex`). Motivo: uma
  publicação de onboarding faz vários commits e deve gerar um único job.
  Scripts e workers que usam `SessionLocal` direto chamam
  `enqueue_pending_reindex` quando precisarem (ou usam o comando síncrono).
- Actor `index_structured_knowledge_base` (`max_retries=0`, 600 s) →
  `index_structured_knowledge_base_by_id`: só trabalha com Base `queued` e
  versão não indexada (debounce); marca `indexing`
  (`structured_index_started_at`) e solta o lock; lê as fontes sem
  `FOR UPDATE`; grava `structured_index_version` com a versão lida no início;
  se o conteúdo avançou, volta a `queued` e reenvia; falha marca `failed` com
  `structured_index_error`.
- Com a flag desligada (testes e ambientes sem worker), a Base fica `pending`
  e a reindexação é manual e síncrona (`POST .../structured-index` ou o
  script `index_structured_knowledge.py`).

Em ambos os modos a reconstrução apaga todos os embeddings da base e os recria
em lotes de `EMBEDDING_BATCH_SIZE`.

**Recuperação de reindexação órfã (emenda E4).**
`reconcile_structured_indexes(db, company_id=None, limit=50)` é limitada
(`FOR UPDATE SKIP LOCKED`) e idempotente: reenvia Base `queued` parada há mais
de `STRUCTURED_INDEX_QUEUED_GRACE_SECONDS` (envio perdido: broker fora do ar,
processo morto entre gravar e enfileirar, requisição que comitou e falhou) e
devolve a `queued` uma Base `indexing` com `structured_index_started_at`
anterior a `STRUCTURED_INDEX_INDEXING_STALE_SECONDS` (worker interrompido).
Reenviar é seguro porque o job descarta Bases fora de `queued` ou já
indexadas. É disparada por:

1. boot do worker (middleware `StructuredIndexRecovery.after_worker_boot`
   envia o actor `reconcile_structured_indexes`);
2. fim de cada job de indexação (varredura global limitada);
3. leitura, por Company: `GET /knowledge/bases`, `GET /knowledge/bases/{id}`
   e `GET /companies/me/readiness`;
4. cron externo, se configurado, enviando o actor `reconcile_structured_indexes`.

Falha ao enviar ao broker é só registrada em log; a Base fica `queued` e cai
nos gatilhos acima. Na Base principal, o índice inclui
até quatro fontes do Perfil (`kind=company_profile`, `knowledge_id` nulo). Até a
0005, políticas não entram como evidência; chegam pelo bloco de regras.

### Onboarding

O template atual vem de `onboarding_templates/default_business_v2.json` (6
seções; cada pergunta com `target` executável e cada seção com `scope`) e é
validado ao carregar: `target` precisa apontar para campo do Perfil, campo de
comportamento do Agent, `faq`/`policy` com categoria válida ou catálogo, e ser
coerente com o `scope`. O v1 continua carregável só para leitura. Um
`KnowledgeOnboardingRun` pertence à Company (`knowledge_base_id` nulo desde a
0004; um rascunho por Company por índice parcial) e guarda `answers`,
`generated_preview`, `published_base_id` e `agent_behavior_applied_at`;
`knowledge/onboarding.build_onboarding_preview(answers, template)` é pura e
roteia cada resposta pelo `target` para `company_profile`, `policies`, FAQ,
produtos, serviços e `agent_behavior`. Publicar (só v2) faz merge no Perfil,
garante a Base principal e cria ou atualiza itens: políticas e FAQ rastreadas
por publicação anterior (`knowledge_onboarding_publications`), produtos e
serviços por nome. `agent_behavior` não é aplicado a Agent algum
(`agent_behavior_pending`). Cada item é commitado separadamente; uma execução
publicada não pode ser republicada. A tabela `knowledge_onboarding_templates`
existe, mas nenhum código grava ou lê nela.

### Documentos

```text
upload (uploaded) → POST /reprocess (queued) → worker process_document
→ processing → ready | failed → POST /index (index queued)
→ worker index_document → indexing → ready | failed
```

Upload valida nome, extensão (`.csv`, `.xlsx`), content-type, tamanho
(`DOCUMENT_MAX_FILE_SIZE_MB`), CSV legível com `,` ou `;`, e XLSX como zip:
estrutura mínima, até 10.000 entradas, soma descompactada até
`DOCUMENT_XLSX_MAX_UNCOMPRESSED_MB`, até `DOCUMENT_MAX_XLSX_SHEETS` planilhas e
contagem de linhas. O binário vai para `LocalDocumentStorage` (escrita
atômica, anti path-traversal) em `DOCUMENT_LOCAL_STORAGE_PATH`. Upload não
enfileira nada.

Processamento gera JSONL normalizado por linha, `schema_summary` com tipos
inferidos e `preview`; limites por `DOCUMENT_MAX_ROWS` (global entre
planilhas), `DOCUMENT_MAX_CELL_CHARACTERS` e
`DOCUMENT_MAX_NORMALIZED_SIZE_MB`. Reprocessar substitui o artefato, apaga
chunks e volta `index_status` para `pending`.

Indexação lê o JSONL, monta chunks por planilha com até
`DOCUMENT_CHUNK_MAX_ROWS` linhas ou `DOCUMENT_CHUNK_MAX_CHARACTERS`
caracteres, embeda em lotes e exige vetores de `EMBEDDING_DIMENSIONS`. Falha
apaga chunks parciais e marca `failed`. Arquivar é terminal para documentos.

`DOCUMENT_STORAGE_BACKEND` só aceita `local`; as variáveis `S3_*` e o MinIO do
Compose são preparação sem código.

## Configuração e flags

Defaults relevantes de `Settings` (`app/core/config.py`):

| Flag | Default | Efeito quando ligada |
|---|---|---|
| `PLAN_LIMITS_ENABLED` | false | limita canais e Agents por plano (`billing/plans.py`) |
| `INTENT_EMBEDDINGS_ENABLED` | false | classificação semântica por exemplos antes do LLM pequeno |
| `INTENT_CLASSIFIER_ENABLED` | false | LLM pequeno para intenção quando as camadas anteriores não decidem |
| `APPOINTMENT_EXTRACTOR_ENABLED` | false | LLM pequeno sugere serviço/data/hora para a V1 |
| `SCHEDULING_ENGINE_VERSION` | `v1` | `v2` troca a capability de agenda pelo especialista com sessão |
| `AGENT_ROUTER` | `deterministic` | `llm` usa o planner (spec 0008), com fallback para o determinístico |
| `CHANNEL_DELIVERY_MODE` | `disabled` | ver tabela de entrega acima |
| `ZERNIO_SEND_ENABLED` | false | segunda trava dos modos reais |
| `Agent.appointments_enabled` | false (por Agent) | permite agenda conversacional |

Atenção: `ai_provider` tem default `"openai"` no código, mas só `ollama` está
implementado. Sem `AI_PROVIDER=ollama` no ambiente, chat e embeddings falham
como `provider_unavailable` ou `retrieval_unavailable`. O `.env.example` já
define `ollama`.

Variáveis declaradas e sem leitura no código: `AI_API_KEY`, `AI_MODEL`,
`S3_*`, `EMAIL_REPLY_TO`, `RESEND_WEBHOOK_SECRET`,
`CONVERSATION_RETENTION_DAYS`, `SCHEDULING_AGENT_V2_MAX_TURNS`.

## Testes

`tests/conftest.py` carrega `backend/.env`, exige `DATABASE_URL_TEST` diferente
de `DATABASE_URL`, sobrescreve `DATABASE_URL` e `APP_ENV=test` antes de
importar a aplicação, e trunca `companies` em cascata antes de cada teste
(marker `no_db` pula). O schema precisa estar em `head` no banco de teste.

**A suíte não depende do `.env`.** `PINNED_TEST_ENVIRONMENT` em
`conftest.py` fixa, antes de importar `app`, Ollama falso
(`http://ollama.test`, `test-key`), classificador/embeddings de intenção e
extractor desligados, `SCHEDULING_ENGINE_VERSION=v1`,
`CHANNEL_DELIVERY_MODE=disabled`, `PLAN_LIMITS_ENABLED=false`, Zernio e Resend
sem chave e `REDIS_URL` numa porta local fechada. Dois fakes globais:

- `block_provider_network` (sessão): `ai.provider.default_transport` devolve
  um `httpx.MockTransport` que levanta `ConnectError`; qualquer
  `OllamaProvider` sem transporte injetado falha como `AIProviderError` sem
  rede (`tests/test_conftest_isolation.py`).
- `fake_embeddings` (autouse): `retrieval`, `structured_indexing` e
  `documents.indexing.get_embedding_provider` devolvem vetores unitários
  determinísticos por hash do texto; o marker `real_embedding_contract`
  desliga o fake.

Os demais pontos de injeção continuam por `monkeypatch` em cada módulo
(`ai.engine.get_ai_provider`, `documents.service.get_document_storage`,
`documents.service.dispatch_processing`); Zernio é coberta por fixtures JSON. `test_vector_retrieval.py` fixa a versão do pgvector
em 0.8.4.

Como rodar (dentro do container `api` ou com um venv local apontando para o
PostgreSQL de desenvolvimento):

```bash
cd backend
ruff check .
pytest -q
alembic check
```

### Estado da suíte e do lint

Baseline verde desde a spec 0002, em 2026-10-27, na branch
`feat/refactor-0002-0009` (PostgreSQL local, sem Ollama nem Zernio).

| Verificação | Resultado |
|---|---|
| `alembic heads` / `alembic check` | `b6a4f8d2c913` (head único); sem diferenças |
| `ruff check .` | sem avisos |
| `pytest -q` (`.env` do exemplo) | 380 aprovados, 0 falhas, ~200 s |
| `pytest -q` (`.env` de desenvolvimento) | 380 aprovados, 0 falhas, ~245 s, sem chamada externa |

Regra: a suíte não depende do `.env`; as variáveis que mudam roteamento,
provedores e entrega são fixadas em `tests/conftest.py`. As 26 falhas
históricas (348/26 em `d424130`) foram resolvidas uma a uma; as decisões
(teste, ambiente ou código) estão em
[../planning/specs/0002-baseline-verde/PLANO.md](../planning/specs/0002-baseline-verde/PLANO.md).

## Dívidas e inconsistências observadas

Itens verificados no código em 2026-10-08. Nenhum foi alterado nesta
documentação.

- **Sem agendador** para `drain_conversation_outbox` e
  `reconcile_channel_delivery_events` (ver fluxo de mensagens).
- **Backend S3 inexistente**: `get_document_storage` lança `RuntimeError` para
  qualquer valor diferente de `local`.
- **`expires_at` nunca é aplicado** em `appointment_drafts` nem em
  `scheduling_agent_sessions`; `get_active` olha só o status. Os status
  `expired`, `completed` e `no_show` dos enums de agenda não são atribuídos
  por código.
- **Tabela morta**: `knowledge_onboarding_templates` (templates vêm do JSON;
  `runs.template_id` fica nulo).
- ~~**Pergunta sem destino**~~: resolvida na spec 0003 (`official_contacts`
  vai para o Perfil; o template v2 usa `target` executável).
- **Convite expirado continua `pending`** e bloqueia novo convite ao mesmo
  e-mail até ser revogado.
- **Código sem uso**: `channels/adapters/instagram.py`, protocolos legados em
  `adapters/base.py`, `shared/schemas.Page`, `ai/context_builder.build_playground_context`,
  `intent_embeddings.classify_intent_by_embedding` (só testes), o ramo pós-LLM
  de `direct_faq_answer` em `ai/engine.py`, e funções de ingestão síncrona em
  `channels/gateway.py` e `channels/adapters/zernio.py` usadas só em testes.
- **Docstrings desatualizadas**: `agents/router.py` (diz que change requests
  não existem), `agent_runtime/runtime.py` (capability só com
  `appointments_enabled`), `channels/adapters/zernio.py` ("futura validação de
  assinatura"), `agent_v2/core.py` e `.env.example` (V2 como "ciclo futuro").
- **`parser.is_confirmation` usa substring**: "sim" casa em "simples";
  `extract_option_index` casa qualquer dígito isolado de 1 a 9.
- **`requeue` em `zernio_manual`** não limpa `delivery_authorized_at`; o job
  reenfileirado continua elegível sem nova autorização.
- **`refresh_health` força `connected`** mesmo em canal previamente
  desconectado; `account.connected` não liga `is_active` (exige `PATCH`).
- **Fora do horário com `pause_automatically`** pausa o Agent inteiro; novas
  mensagens passam a receber 409 no webhook até reativação.
- **Idempotência diferente entre V1 e V2** na criação da reserva
  (`uuid5(draft, message)` vs `inbound_message.id`).
- **`seed_scheduling_demo.py`** consulta regras e vínculos sem filtrar
  `company_id`; o seed de barbearia filtra.
- **`DELETE /scheduling/appointments/{id}`** existe no código e não consta em
  `docs/API.md`.
- **`OutboxSummaryOut.delivery_mode`** expõe a configuração do ambiente a
  qualquer usuário autenticado da empresa.

## Convenções para contribuir

- Novo módulo: pasta em `app/`, include em `app/api/router.py`, import em
  `migrations/env.py`, testes em `tests/`.
- Tenant sempre derivado do token ou de uma relação já validada; nunca aceitar
  `company_id` do cliente. Recurso de outro tenant responde 404.
- Transação antes de efeito externo: persistir `Message` e `ConversationJob`
  juntos, só depois chamar fila ou API externa.
- Ciclos de import entre `channels`, `conversations`, `agent_runtime`,
  `scheduling` e `ai` são resolvidos com imports tardios dentro de funções;
  manter o padrão em vez de reorganizar.
- Enums como `StrEnum` persistidos em `String`; unicidade de negócio em índice
  parcial.
- Workers com `max_retries=0`; retentativa é controlada pelo outbox e por
  checagem de status com `FOR UPDATE` em cada etapa.
- Toda mudança de contrato HTTP atualiza `docs/API.md`; mudança de estrutura
  do backend atualiza [MAPA.md](MAPA.md); regra de produto fica em
  `docs/PRODUCT.md`.
