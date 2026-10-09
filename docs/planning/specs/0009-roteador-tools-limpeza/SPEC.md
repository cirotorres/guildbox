# 0009 — Roteador por inferência, fase 2: `tools` e limpeza do determinístico

| Campo | Valor |
|---|---|
| Status | aprovada (execução condicionada à meta da 0008) |
| Branch | `feat/0009-roteador-tools-limpeza` |
| Item do ROADMAP | K1 item 3; [0001](../0001-conhecimento-rag-roteamento/SPEC.md) §4.6 fase 2 |
| Criada em | 2026-10-09 |
| Aprovada em | 2026-10-09 |

Depende de: [0008](../0008-roteador-inferencia-f1/SPEC.md) concluída **e**
meta de troca do default atingida (acurácia ≥ 95 %/≥ 90 %, p95 ≤ 2,5 s,
fallback ≤ 3 %). Se a meta não for atingida, esta spec volta a rascunho e o
QUADRO registra o motivo.

## Problema

Após 0008 coexistem dois roteadores, o modelo pequeno faz uma chamada extra
por turno, e o código determinístico legado (embeddings de intenção,
boosts de retrieval, `policy.py`, detectores `_is_*`, parser V1) continua
no repositório sem uso no caminho padrão.

## Objetivo

Tornar `llm` o único roteador, permitir que o modelo principal planeje e
responda em uma chamada quando suportar `tools`, e remover o código
determinístico que deixou de ter papel.

## Fora de escopo

- novas rotas ou capabilities;
- remoção da agenda V1 do banco (`appointment_drafts` permanece até spec
  própria da agenda);
- mudança de provedor.

## Comportamento esperado

### 1. `tools` no modelo principal

- `AIProvider.chat` ganha `tools: list[dict] | None` e devolve em
  `AICompletion.tool_calls: list[ToolCall]` (`name`, `arguments: dict`)
  quando o modelo responder com chamadas de ferramenta (campo
  `message.tool_calls` do Ollama).
- Ferramentas expostas (`agent_runtime/tools.py`), com schema Pydantic:
  `search_knowledge(query)`, `lookup_catalog(CatalogLookupQuery)`,
  `open_scheduling(SchedulingSignal)`, `request_human(reason)`,
  `reply_human_offer(accept|decline)`.
- Modo `AGENT_ROUTER=tools`: o runtime envia `system + Ficha + histórico +
  mensagem` com `tools` ao modelo principal; executa até
  `AGENT_ROUTER_MAX_TOOL_ROUNDS` (default 2) rodadas: cada `tool_call` é
  executado pelo mesmo executor da 0008, o resultado volta como mensagem
  `tool`, e a resposta final em texto passa pelos guardrails pós.
  `open_scheduling` e `request_human` encerram o turno (controle passa à
  capability ou ao handoff) sem nova chamada ao modelo.
- Se o modelo configurado não suportar `tools` (HTTP 400 do Ollama cuja
  mensagem contenha "does not support tools"), o runtime cai para `llm`
  (0008) no mesmo turno e registra `router_fallback:tools_unsupported`. Não
  há heurística por ausência de `tool_calls`: um turno sem ferramenta é uma
  resposta direta válida.
- `AGENT_ROUTER` default passa a `llm`; `tools` é opt-in até medir no eval
  (`make local-eval-router --mode tools`).

### 2. Remoções

| Remover | Substituído por |
|---|---|
| `agent_runtime/intent_embeddings.py`, variáveis `INTENT_EMBEDDINGS_*` | planner |
| `agent_runtime/intent_classifier.py`, variáveis `INTENT_CLASSIFIER_*`, `INTENT_DECISION_*` | planner |
| `agent_runtime/intents.py` exceto `normalize_message` e `HUMAN_PATTERNS` (movidos para `agent_runtime/guardrails.py`); `AgentIntent` e `AgentTurnContext.intent` | planner + guardrail de humano; a V2 lê `context.planner.scheduling_signal.operation` (`create`/`status`/`cancel`/`info`) onde hoje compara `context.intent` com `BUSINESS_INFO_QUESTION`/`APPOINTMENT_CREATE_REQUEST` (oito pontos em `agent_runtime/scheduling.py`, inclusive `_is_appointment_status_request(message, intent)`) |
| `ai/instant_responses.py` | `agent_runtime/replies.py` por `social_kind` |
| `scheduling/policy.py` | `scheduling_signal` do planner; mensagens fixas migram para `replies.py` |
| `scheduling/parser.py`, `scheduling/extractor.py`, `scheduling/resolver.py`, `scheduling/conversation.py`, `scheduling/responses.py`, `scheduling/drafts.py`, `scheduling/confirmation.py`, `scheduling/core.py`, `scheduling/types.py`, `AppointmentCapability` (V1), `SCHEDULING_ENGINE_VERSION`, `APPOINTMENT_EXTRACTOR_*` | V2 como único motor. O que a V2 ainda usa de `scheduling/core.py` (`list_schedulable_services_for_agent`, `has_active_draft`) migra para `scheduling/service.py`/`repository.py` ou deixa de ser necessário (`has_active_draft` cai com a V1; serviços vêm de `lookup` desde 0006). Mensagens fixas de `policy.py` vão para `replies.py` |
| detectores `_is_catalog_question`, `_is_available_days_question`, `_is_real_appointment_cancel_request`, `_is_appointment_status_request`, `_augment_memory_from_message` em `agent_runtime/scheduling.py` | `scheduling_signal` do planner (a V2 mantém seleção de slot e confirmação por texto curto, que são validação contra memória, não roteamento) |
| `_scheduling_faq_boost`, `_expand_query_tokens`, `looks_like_scheduling_info_query` em `ai/retrieval.py` (`_price_catalog_boost` e `looks_like_price_query` já saem na 0006) | `retrieval_query` + `lookup` |
| `conversations/pipeline._confirms_human_offer`, `_declines_human_offer`, `_clean_short_reply` | `human_offer_reply` |
| `evaluations/intent_cases_50.json`, `tests/test_intent_evaluation_cases.py`, `scripts/evaluate_intents.py`, alvo `local-eval-intents` | `router_cases.json`, `test_router_cases.py`, `local-eval-router` |
| tabela `knowledge_onboarding_templates` e `runs.template_id` | nada (template vem do JSON) |
| `AIProvider.complete(str)` e `_CHAT_SYSTEM_MESSAGE` | `chat(messages)` em todos os chamadores (V2, extractor já removido) |

A agenda V1 e seus testes (`test_scheduling_core_units.py`,
`test_scheduling_extractor.py`, casos V1 em `test_conversation_pipeline.py`
e `test_scheduling.py`) são removidos; os cenários de conversa que ainda
fazem sentido são reescritos contra a V2 com planner fake.

### 3. Documentação final

`CONVERSATION_FLOW.md` descreve só o fluxo novo; `SCHEDULING.md` remove a
seção V1; `SCHEDULING_AGENT_V2.md` passa a ser o documento da agenda;
`TECNICO.md`/`MAPA.md` atualizados (módulos, variáveis, workers, testes);
`HISTORY.md` registra a remoção e a contagem de linhas removidas.

## Critérios de aceite

- **CA-1** `OllamaProvider.chat(tools=…)` envia `tools` e devolve
  `tool_calls` parseados; sem `tool_calls`, `content` normal.
- **CA-2** Modo `tools`: pergunta de preço → o modelo (fake) chama
  `lookup_catalog`, o executor devolve itens como mensagem `tool`, a
  resposta final cita o preço da tabela; total de 2 chamadas ao provider.
- **CA-3** Modo `tools`: `open_scheduling` encerra o turno e a V2 assume na
  mesma mensagem; `request_human` gera handoff sem nova chamada.
- **CA-4** HTTP 400 "does not support tools" → fallback `llm` no mesmo turno
  e warning `router_fallback:tools_unsupported`; turno sem `tool_calls` é
  tratado como resposta direta, sem fallback.
- **CA-5** `AGENT_ROUTER_MAX_TOOL_ROUNDS` respeitado: na terceira rodada o
  runtime responde com o melhor conteúdo disponível ou oferta de humano.
- **CA-6** Nenhum dos símbolos/arquivos da tabela de remoções existe
  (`grep` em teste de arquitetura `tests/test_architecture_cleanup.py`
  verifica ausência de módulos e de variáveis em `Settings`).
- **CA-7** `.env.example` não contém variáveis removidas; `Settings` não as
  aceita (teste de que `INTENT_CLASSIFIER_ENABLED=true` no ambiente não
  quebra e é ignorado).
- **CA-8** Migration remove `knowledge_onboarding_templates` e
  `knowledge_onboarding_runs.template_id`; `appointment_drafts` permanece.
  `alembic check` limpo.
- **CA-9** Suíte verde com `AGENT_ROUTER=llm` como default e sem Ollama
  real (planner fake nas fixtures); `make local-eval-router` roda nos dois
  modos.
- **CA-10** Redução de linhas em `app/` registrada em `HISTORY.md` (meta
  indicativa: ≥ 2.000 linhas).
- **CA-11** Docs da §3 atualizadas.

## Impacto

| Área | Mudança |
|---|---|
| Módulos | `ai/provider.py`, `agent_runtime/tools.py` novo, `agent_runtime/guardrails.py` novo, `agent_runtime/runtime.py`, remoções listadas |
| Tabelas e migration | drop `knowledge_onboarding_templates`; drop `knowledge_onboarding_runs.template_id` |
| Variáveis de ambiente | remove `INTENT_*`, `APPOINTMENT_EXTRACTOR_*`, `SCHEDULING_ENGINE_VERSION`; adiciona `AGENT_ROUTER_MAX_TOOL_ROUNDS=2`; `AGENT_ROUTER` default `llm` |
| API | nenhuma |
| Frontend | nenhuma obrigatória |
| Workers e scripts | remove `evaluate_intents.py`; `Makefile` sem `local-eval-intents` |

## Decisões tomadas

- Remover a V1 da agenda nesta spec: manter dois motores sem roteador
  determinístico não faz sentido; a V2 já cobre criação, consulta e
  cancelamento.
- `tools` opt-in até medir: o ganho de latência só vale se o modelo
  principal escolher ferramentas com a mesma acurácia do planner.

## Riscos e pontos em aberto

- Grande remoção em uma spec; mitigada pela ordem: primeiro `tools` com
  testes, depois remoções em commits separados por tabela, com a suíte
  verde a cada commit.
- `appointment_drafts` fica órfã no schema até a spec da agenda decidir.
