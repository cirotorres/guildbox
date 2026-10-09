# 0009 — Plano de execução

| Campo | Valor |
|---|---|
| Spec | [SPEC.md](SPEC.md) |
| Branch | `feat/0009-roteador-tools-limpeza` |
| Iniciado em | |
| Concluído em | |

Pré-condição registrada no QUADRO: meta da 0008 atingida (3 execuções de
`make local-eval-router` anexadas em `docs/STATE.md`).

## Baseline

| Verificação | Comando | Resultado | Data |
|---|---|---|---|
| Lint | `ruff check .` | | |
| Testes | `pytest -q` | | |
| Schema | `alembic check` | | |
| Avaliação | `make local-eval-router` | | |

Convenção dos passos **Red**: quando a tarefa não indicar outro comando, o
comando é `pytest -q <arquivo_de_teste>` e a falha esperada é
`ImportError`/`AttributeError` para símbolo ainda inexistente,
`AssertionError` quando o comportamento muda, ou, nos testes de ausência,
`assert` falhando porque o módulo/símbolo ainda existe. Tarefas sem linha
**Refactor** não preveem refatoração.

## Ordem

```text
T1 provider tools ─ T2 tools.py ─ T3 runtime modo tools ─ T4 fallback tools_unsupported ─ T5 default llm
T6 remoção: intenção ─ T7 remoção: agenda V1 ─ T8 remoção: retrieval/pipeline ─ T9 remoção: schema ─ T10 teste de arquitetura ─ T11 docs
```

Cada tarefa de remoção é um commit com a suíte verde. Se uma remoção
quebrar comportamento coberto por teste da V2, o teste é reescrito contra a
V2 antes da remoção (Red/Green no mesmo commit).

## Tarefas

### T1 — `tools` e `tool_calls` no provider

- Critérios cobertos: CA-1
- Arquivos: `app/ai/provider.py` (`ToolCall`, `AICompletion.tool_calls`,
  `chat(tools=…)`, mensagem `tool`), `tests/test_ai_provider.py`.
- [ ] **Red**: `test_chat_sends_tools_and_parses_tool_calls`,
      `test_chat_without_tool_calls_returns_content`.
- [ ] **Green**: implementação.
- [ ] **Commit**: `feat(ai): tools no provider`

### T2 — Definição das ferramentas

- Critérios cobertos: CA-2, CA-3
- Arquivos: `app/agent_runtime/tools.py` (schemas Pydantic → JSON schema
  das 5 ferramentas; `execute_tool(context, call) -> ToolResult`),
  `tests/test_agent_tools.py`.
- [ ] **Red**: `test_tool_schemas_are_valid_and_named`,
      `test_execute_lookup_catalog_returns_items`,
      `test_execute_open_scheduling_and_request_human_end_turn`.
- [ ] **Green**: implementação reutilizando o executor da 0008.
- [ ] **Commit**: `feat(runtime): ferramentas do agente`

### T3 — Modo `tools` no runtime

- Critérios cobertos: CA-2, CA-3, CA-5
- Arquivos: `app/agent_runtime/runtime.py`, `app/core/config.py`
  (`agent_router_max_tool_rounds`), `tests/test_agent_runtime_tools.py`.
- [ ] **Red**: `test_tools_mode_price_question_two_calls`,
      `test_tools_mode_open_scheduling_hands_to_v2_same_turn`,
      `test_tools_mode_respects_max_rounds`.
- [ ] **Green**: implementação.
- [ ] **Commit**: `feat(runtime): planejamento e resposta em uma chamada`

### T4 — Fallback quando o modelo não suporta `tools`

- Critérios cobertos: CA-4
- Arquivos: `app/agent_runtime/runtime.py`, testes.
- [ ] **Red**: `test_tools_unsupported_falls_back_to_llm_with_warning`.
- [ ] **Green**: implementação.
- [ ] **Commit**: `feat(runtime): fallback de tools para planner`

### T5 — Default `llm`

- Critérios cobertos: CA-9
- Arquivos: `app/core/config.py`, `.env.example`, `tests/conftest.py`
  (fixture `fake_planner` autouse quando `AGENT_ROUTER=llm`).
- [ ] **Red**: suíte com default novo falha onde depende do roteador antigo.
- [ ] **Green**: fixtures e ajustes.
- [ ] **Commit**: `feat(config): roteador llm como padrão`

### T6 — Remoção: camadas de intenção

- Critérios cobertos: CA-6, CA-7
- Arquivos: remover `intent_embeddings.py`, `intent_classifier.py`,
  `ai/instant_responses.py`, `evaluations/intent_cases_50.json`,
  `tests/test_intent_evaluation_cases.py`, `tests/test_agent_intent_classifier.py`,
  `tests/test_ai_instant_responses.py`, `scripts/evaluate_intents.py`;
  criar `agent_runtime/guardrails.py` com `normalize_message` e
  `HUMAN_PATTERNS`; `Settings` sem `intent_*`; `Makefile` sem
  `local-eval-intents`.
- [ ] **Red**: `tests/test_architecture_cleanup.py::test_intent_modules_absent`.
- [ ] **Green**: remoção.
- [ ] **Commit**: `refactor(runtime): remove camadas determinísticas de intenção`

### T7 — Remoção: agenda V1

- Critérios cobertos: CA-6
- Arquivos: remover `scheduling/policy.py`, `parser.py`, `extractor.py`,
  `resolver.py`, `conversation.py`, `responses.py`, `drafts.py`,
  `confirmation.py`, `core.py`, `types.py`, `AppointmentCapability`,
  `SCHEDULING_ENGINE_VERSION`, `APPOINTMENT_EXTRACTOR_*`; em
  `agent_runtime/scheduling.py` trocar os usos de `context.intent` e
  `scheduling_policy.*` por `context.planner.scheduling_signal` e
  `replies.*`, mover `list_schedulable_services_for_agent` para
  `scheduling/service.py` se ainda for usado; `AgentTurnContext.intent`
  removido em `capabilities.py`; detectores listados na SPEC; testes V1;
  reescrever cenários úteis em `tests/test_scheduling_agent_v2_runtime.py`
  com planner fake.
- [ ] **Red**: `test_architecture_cleanup.py::test_scheduling_v1_absent`;
      cenários V2 reescritos falham antes da reescrita do código onde a V2
      ainda dependia dos detectores.
- [ ] **Green**: remoção e reescrita.
- [ ] **Commit**: `refactor(scheduling): V2 como único motor conversacional`

### T8 — Remoção: heurísticas de retrieval e pipeline

- Critérios cobertos: CA-6
- Arquivos: `ai/retrieval.py` (boosts/termos), `conversations/pipeline.py`
  (regex de oferta de humano), `ai/provider.py` (`complete`,
  `_CHAT_SYSTEM_MESSAGE`), chamadores da V2 passam a `chat`.
- [ ] **Red**: `test_architecture_cleanup.py::test_retrieval_and_pipeline_heuristics_absent`.
- [ ] **Green**: remoção.
- [ ] **Commit**: `refactor(ai): remove heurísticas de roteamento`

### T9 — Remoção: schema

- Critérios cobertos: CA-8
- Arquivos: migration `<rev>_drop_onboarding_templates.py`
  (drop `knowledge_onboarding_templates`, drop `runs.template_id`),
  `knowledge/models.py`.
- [ ] **Red**: `tests/test_schema_0009.py::test_templates_table_absent`.
- [ ] **Green**: migration; `alembic check`.
- [ ] **Commit**: `feat(schema): remove tabela morta de templates`

### T10 — Teste de arquitetura e contagem

- Critérios cobertos: CA-6, CA-7, CA-10
- Arquivos: `tests/test_architecture_cleanup.py` (consolidado),
  `docs/HISTORY.md` (linhas removidas via `git diff --stat main..HEAD -- backend/app`).
- [ ] **Green**: todos os `test_*_absent` verdes; `Settings` já usa
      `extra="ignore"`, então variáveis removidas no ambiente são ignoradas;
      `test_settings_ignore_removed_vars` apenas fixa isso.
- [ ] **Commit**: `test: arquitetura sem roteador determinístico`

### T11 — Documentação

- Critérios cobertos: CA-11
- Arquivos: `docs/features/CONVERSATION_FLOW.md`, `docs/features/SCHEDULING.md`,
  `docs/features/SCHEDULING_AGENT_V2.md`, `docs/backend/TECNICO.md`,
  `docs/backend/MAPA.md`, `docs/ARCHITECTURE.md`, `.env.example`,
  `docs/STATE.md`, `docs/HISTORY.md`.
- [ ] **Commit**: `docs: roteador por inferência fase 2`

## Desvios do plano

## Verificação final

| Verificação | Comando | Resultado | Data |
|---|---|---|---|
| Lint | `ruff check .` | | |
| Testes | `pytest -q` | | |
| Schema | `alembic check` | | |
| Avaliação | `make local-eval-router` e `--mode tools` | | |

| Critério | Evidência | Resultado |
|---|---|---|
| CA-1 | `test_ai_provider.py` (2) | |
| CA-2 | `test_tools_mode_price_question_two_calls` | |
| CA-3 | `test_tools_mode_open_scheduling_hands_to_v2_same_turn`, `test_execute_open_scheduling_and_request_human_end_turn` | |
| CA-4 | `test_tools_unsupported_falls_back_to_llm_with_warning` | |
| CA-5 | `test_tools_mode_respects_max_rounds` | |
| CA-6 | `test_architecture_cleanup.py` | |
| CA-7 | `test_architecture_cleanup.py::test_settings_ignore_removed_vars` | |
| CA-8 | `test_schema_0009.py` + `alembic check` | |
| CA-9 | suíte verde com default `llm`; eval nos dois modos | |
| CA-10 | `HISTORY.md` | |
| CA-11 | revisão manual | |

## Encerramento

- [ ] `docs/STATE.md`
- [ ] documentos da funcionalidade
- [ ] `docs/API.md` (sem mudança)
- [ ] `docs/backend/MAPA.md`
- [ ] `docs/ROADMAP.md`
- [ ] entrada em `docs/HISTORY.md`
- [ ] merge em `main` e branch apagada
- [ ] `docs/planning/QUADRO.md` atualizado
