# 0002 — Baseline verde: suíte, lint e independência do ambiente

| Campo | Valor |
|---|---|
| Status | aprovada |
| Branch | `fix/0002-baseline-verde` |
| Item do ROADMAP | pré-requisito do processo (QUADRO, candidata 1) |
| Criada em | 2026-10-09 |
| Aprovada em | 2026-10-09 |

## Problema

Em `main` (HEAD `abd6f0d`), com `.env` derivado de `.env.example` e banco de
teste local, a suíte termina com **26 falhas e 348 aprovados** e o Ruff com
**9 avisos**. Reproduzido em 2026-10-09 (`pytest -q`, 200 s). Nenhuma spec de
código pode começar com baseline vermelha.

Além disso, a suíte **depende do `.env`**: executada com o `.env` de
desenvolvimento (chave do Ollama preenchida, V2 ligada, embeddings e
classificador ativos) ela faz chamadas reais ao Ollama Cloud, leva 349 s e
termina com 36 falhas diferentes. Testes não podem variar com o ambiente da
máquina.

## Objetivo

Suíte verde, Ruff limpo e `alembic check` limpo em `main`, com testes que
produzem o mesmo resultado independentemente do `.env` local e sem acessar
provedores externos.

## Fora de escopo

- qualquer mudança de comportamento do produto além das decisões
  teste-a-teste abaixo;
- as dívidas listadas em `TECNICO.md` que não quebram teste;
- o trabalho das specs 0003 a 0009.

## Comportamento esperado

### 1. Isolamento do ambiente nos testes

`tests/conftest.py` passa a fixar, **antes de importar `app`**, as variáveis
que influenciam roteamento e provedores, sobrescrevendo o `.env`:

```text
OLLAMA_API_KEY=test-key            OLLAMA_CHAT_MODEL=test-chat
OLLAMA_BASE_URL=http://ollama.test OLLAMA_EMBEDDING_BASE_URL=http://ollama.test
INTENT_CLASSIFIER_ENABLED=false    INTENT_EMBEDDINGS_ENABLED=false
APPOINTMENT_EXTRACTOR_ENABLED=false SCHEDULING_ENGINE_VERSION=v1
CHANNEL_DELIVERY_MODE=disabled     PLAN_LIMITS_ENABLED=false
```

e instala um **transporte HTTP que falha** (`httpx.MockTransport` que
levanta `httpx.ConnectError`) como padrão do `OllamaProvider` em testes, de
modo que qualquer chamada não mockada a chat ou embedding falhe rápido e de
forma visível, nunca saia para a rede. Uma fixture `fake_embeddings`
(autouse) substitui `retrieval.get_embedding_provider`,
`structured_indexing.get_embedding_provider` e
`documents.indexing.get_embedding_provider` por um provedor determinístico
(vetor por hash do texto, dimensão `EMBEDDING_DIMENSIONS`), exceto nos
testes marcados `@pytest.mark.real_embedding_contract` (os que verificam
erro quando o provedor cai).

Testes que precisam de outro valor usam `monkeypatch.setattr(settings,
...)` como já fazem hoje.

### 2. Decisão teste a teste

Critério geral: se o comportamento atual do código é uma decisão de produto
registrada em commit ou doc (FAQ direta, confirmação direta na agenda V1,
formato `dd/mm` na V2), **o teste muda**; se o código contraria regra de
`PRODUCT.md` ou a própria doc da funcionalidade, **o código muda**.

| # | Teste | Causa observada | Decisão |
|---|---|---|---|
| 1 | `test_ai_playground.py::test_playground_uses_institutional_faq_for_company_overview` | FAQ institucional não atinge 0,70 lexical para "a respeito da empresa" e o modelo é chamado | **teste**: aceitar chamada ao modelo (a 0005 torna isso o padrão); manter asserção de que a FAQ é a primeira fonte |
| 2 | `test_conversation_pipeline.py::test_pipeline_persists_ai_response_and_uses_recent_history` | "Qual é o horário?" casa FAQ forte → resposta direta sem modelo (`ai_called=False`) | **teste**: usar mensagem sem FAQ forte para o primeiro turno ou aceitar `ai_called=False` no primeiro e `True` no segundo; manter o objetivo (histórico no prompt) |
| 3 | `::test_pipeline_offers_human_before_handoff_on_missing_knowledge` | sem evidência → busca em documentos → provedor de embedding não mockado → `retrieval_unavailable` → `waiting_human` | **ambiente** (§1): com `fake_embeddings` volta a gerar `human_offer_pending` |
| 4 | `::test_pipeline_allows_customer_to_decline_human_offer` | idem 3 | **ambiente** |
| 5 | `::test_pipeline_cancels_appointment_draft_and_returns_to_general_ai` | após cancelar, "qual o horário?" casa FAQ direta → 0 prompts | **teste**: asserção passa a verificar a resposta da FAQ (ou mensagem sem FAQ) |
| 6 | `::test_pipeline_pauses_active_appointment_draft_on_off_topic_message` | idem 5 | **teste** |
| 7 | `::test_duplicate_inbound_does_not_call_ai_or_create_second_response` | idem 5 (primeiro turno não chama IA) | **teste**: garantir 1 resposta e 0 duplicata, sem exigir prompt |
| 8 | `::test_pipeline_stops_ai_while_waiting_or_under_human_service` | idem | **teste** |
| 9 | `::test_memory_reset_excludes_old_history_and_closed_duplicate_stays_closed` | `prompts[0]` inexistente (FAQ direta) | **teste**: mensagem sem FAQ forte |
| 10 | `::test_processing_lease_defers_next_message_and_retry_resumes` | idem | **teste** |
| 11 | `::test_local_channel_gateway_deduplicates_inbound_fixture` | idem | **teste** |
| 12 | `::test_failure_after_inbound_is_recoverable_without_duplicate_message` | `run_for_agent` nunca é chamado porque… **não**: `run_for_agent` é o que foi substituído e deveria levantar; verificar se a exceção é capturada por `_process_claimed_message` | **investigar**: se o pipeline engole `RuntimeError`, é **código** (regra 8 de `PRODUCT.md`: persistir antes de entregar não autoriza esconder falha); se a mensagem casa FAQ direta antes de `run_for_agent`… não casa (FAQ direta é interna a `run_for_agent`). Resultado esperado: código |
| 13 | `::test_pipeline_keeps_open_appointment_draft_for_followup_details` | V1 agora oferece slots agrupados por período em vez de perguntar "horário ou período" | **teste**: refletir oferta agrupada (comportamento de `8032564`) |
| 14 | `::test_pipeline_uses_optional_extractor_without_general_ai` | com extractor mockado a V1 vai para `waiting_human` | **investigar**: se `appointments_enabled` ou o draft não são respeitados, é **código**; se o fluxo mudou para confirmação direta, é **teste** |
| 15 | `::test_pipeline_combines_professional_and_time_preferences` | V1 confirma direto quando serviço, data, hora e profissional estão completos | **teste**: esperar "Posso confirmar…" |
| 16 | `::test_pipeline_handles_another_appointment_without_general_ai` | idem 15 | **teste** |
| 17 | `test_scheduling_agent_v2_runtime.py::test_appointment_capability_v2_executes_offer_slots_action` | formato `dd/mm` em vez de `dd/mm/aaaa` | **teste** |
| 18 | `::test_appointment_capability_v2_forces_offer_slots_when_memory_is_ready` | idem | **teste** |
| 19 | `::test_appointment_capability_v2_offers_other_period_when_requested_period_has_no_slots` | idem | **teste** |
| 20 | `test_scheduling_api.py::test_confirmed_appointment_blocks_same_professional_for_other_service` | `AppointmentManualCreate.idempotency_key` é obrigatório e o payload do teste não envia | **teste** (incluir `idempotency_key`), confirmando em `API.md` que o campo é obrigatório; se `API.md` o descrever como opcional, então **código** |
| 21 | `test_scheduling_core_units.py::test_parser_extracts_core_fields_without_model_authority` | `looks_like_operation=False` para "Quero corte masculino dia 30 às 15 horas" | **código**: a frase é claramente operacional e `policy.looks_like_scheduling_operation` deve aceitar "quero <serviço> dia N às H" (há padrão para `dia \d+ … \d+h`; verificar "horas" por extenso) |
| 22 | `::test_resolver_applies_service_and_offered_slot_selection` | `service_matched=False` ao escolher opção "1" com serviço já em memória | **investigar** no resolver; provável **código** (regressão de `3e42d5d`) |
| 23 | `::test_resolver_does_not_guess_service_when_natural_text_is_ambiguous` | resolver escolhe "Plano inicial" quando há dois candidatos parecidos | **código**: ambiguidade não pode virar escolha silenciosa (regra 29 de `PRODUCT.md`) |
| 24 | `::test_parser_treats_stop_scheduling_phrases_as_cancel` | `NameError: selected` no próprio teste | **teste**: separar a asserção de `responses.confirmation` para o teste que define `selected` |
| 25 | `test_zernio_adapter.py::test_resolves_tenant_from_linked_account_and_deduplicates` | reutiliza `FakeChatProvider` do pipeline; "Qual é o horário?" → FAQ direta → 0 prompts | **teste** |
| 26 | `test_zernio_webhook.py::test_worker_processes_persisted_message_after_ack` | idem 25 | **teste** |

Os três itens "investigar" têm de terminar com decisão registrada no PLANO
("Desvios do plano") e, quando for código, com o motivo em uma linha no
commit.

### 3. Ruff

| Aviso | Correção |
|---|---|
| `I001` em `scheduling/conversation.py`, três migrations, `tests/test_intent_evaluation_cases.py` | `ruff check --fix` |
| `F401` `re` e `AppointmentDraft` em `scheduling/conversation.py` | remover imports |
| `F841`/`F821` `selected` em `tests/test_scheduling_core_units.py` | resolvido pelo item 24 |

### 4. Documentação da baseline

- `docs/backend/TECNICO.md` seção "Estado da suíte e do lint": substituir pelo
  resultado verde, data e a regra "a suíte não depende do `.env`; variáveis
  fixadas em `conftest.py`".
- `docs/DEVELOPMENT.md`: como rodar a suíte (`DATABASE_URL_TEST` continua
  obrigatória) e que nenhuma chave de provedor é necessária.
- `docs/planning/QUADRO.md`: baseline verde registrada.

## Critérios de aceite

- **CA-1** `./.venv/bin/pytest -q` termina com 0 falhas em `main` após o
  merge, com `.env` derivado de `.env.example` **e** com o `.env` de
  desenvolvimento (mesmo resultado nos dois).
- **CA-2** A suíte não abre conexão de rede: teste
  `tests/test_conftest_isolation.py::test_unmocked_provider_call_fails_fast`
  verifica que `build_ai_provider().complete("x")` levanta
  `AIProviderError` em menos de 1 s.
- **CA-3** `./.venv/bin/ruff check .` sem avisos.
- **CA-4** `./.venv/bin/alembic check` sem diferenças.
- **CA-5** Cada um dos 26 testes da tabela tem decisão aplicada (teste,
  ambiente ou código) e os três "investigar" têm registro em "Desvios do
  plano".
- **CA-6** Nenhum teste foi marcado `skip`/`xfail` nem removido; contagem de
  testes coletados ≥ 374.
- **CA-7** `TECNICO.md` e `DEVELOPMENT.md` atualizados; `QUADRO.md` com a
  baseline verde e a data.

## Impacto

| Área | Mudança |
|---|---|
| Módulos | `tests/conftest.py`; testes listados; possivelmente `scheduling/policy.py`, `scheduling/resolver.py`, `conversations/pipeline.py` (itens 12, 14, 21, 22, 23) |
| Tabelas e migration | nenhuma (só ordenação de imports em migrations) |
| Variáveis de ambiente | nenhuma nova; fixadas em testes |
| API | nenhuma |
| Frontend | nenhuma |
| Workers e scripts | nenhum |

## Decisões tomadas

- Isolar o ambiente nos testes em vez de documentar "rode com tal `.env`":
  a regra de baseline verde só é verificável se o resultado for o mesmo
  em qualquer máquina.
- Aceitar o comportamento atual de FAQ direta nos testes, mesmo sabendo que
  a 0005 o remove: a baseline protege o que existe hoje; a 0005 reescreve
  esses testes de novo com Red/Green próprio.

## Riscos e pontos em aberto

- Os itens "investigar" podem revelar regressões reais de agenda V1; se a
  correção for maior que algumas linhas, abrir item na candidata de agenda
  (QUADRO, ordem 2) e, nesta spec, ajustar o teste para o comportamento
  atual com comentário `# TODO 0002: ver QUADRO`. Isso é registrado em
  "Desvios do plano" e não é `skip`.
