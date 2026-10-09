# 0008 — Plano de execução

| Campo | Valor |
|---|---|
| Spec | [SPEC.md](SPEC.md) |
| Branch | `feat/0008-roteador-inferencia-f1` |
| Iniciado em | |
| Concluído em | |

## Baseline

| Verificação | Comando | Resultado | Data |
|---|---|---|---|
| Lint | `ruff check .` | | |
| Testes | `pytest -q` | | |
| Schema | `alembic check` | | |

## Ordem

```text
T1 contrato + schema ─ T2 plan_turn (provider, timeout, fallback) ─ T3 settings/provider
T4 replies.py ─ T5 runtime/executor ─ T6 V2 com sinal ─ T7 engine params ─ T8 pipeline oferta humano
T9 telemetria ─ T10 router_cases + conversão ─ T11 evaluate_router + make ─ T12 debug ─ T13 docs
```

Convenção dos passos **Red**: quando a tarefa não indicar outro comando, o
comando é `pytest -q <arquivo_de_teste>` e a falha esperada é
`ImportError`/`AttributeError` para símbolo ainda inexistente ou
`AssertionError` quando o comportamento muda. Tarefas sem linha **Refactor**
não preveem refatoração.

Regra do ciclo: todos os testes existentes continuam rodando com
`AGENT_ROUTER=deterministic` (default). Os testes novos fixam
`AGENT_ROUTER=llm` via `monkeypatch` nas `Settings` e usam
`FakePlannerProvider` (devolve JSON pré-definido por mensagem).

## Tarefas

### T1 — Contrato do planner

- Critérios cobertos: CA-1 (schema)
- Arquivos: `app/agent_runtime/planner.py` (`PlannerRoute`,
  `PlannerDecision`, `CatalogQueryPayload`, `SchedulingSignal`,
  `PlannerInput`, `PlannerState`), `tests/test_agent_planner.py`.
- [ ] **Red**: `test_decision_schema_has_additional_properties_false`,
      `test_decision_rejects_unknown_route_and_extra_field`.
- [ ] **Green**: modelos Pydantic.
- [ ] **Commit**: `feat(runtime): contrato do planner`

### T2 — `plan_turn`

- Critérios cobertos: CA-1, CA-2, CA-3
- Arquivos: `app/agent_runtime/planner.py` (`build_planner_messages`,
  `plan_turn`, `PlannerOutcome`), testes.
- [ ] **Red**: `test_plan_turn_sends_format_and_parses_decision`,
      `test_plan_turn_fallback_on_timeout_invalid_json_schema_violation`
      (parametrizado), `test_low_confidence_becomes_clarify_keeping_fields`,
      `test_prompt_includes_state_and_catalog_hint`.
- [ ] **Green**: implementação.
- [ ] **Commit**: `feat(runtime): plan_turn com fallback auditável`

### T3 — Settings e provider do roteador

- Critérios cobertos: suporte a CA-2, CA-10
- Arquivos: `app/core/config.py` (`agent_router*`), `app/ai/provider.py`
  (`build_router_provider`), `.env.example`, `tests/test_ai_provider.py`.
- [ ] **Red**: `test_build_router_provider_uses_router_settings_with_fallback_to_ollama_defaults`.
- [ ] **Green**: implementação.
- [ ] **Commit**: `feat(config): variáveis do roteador`

### T4 — Respostas fixas centralizadas

- Critérios cobertos: CA-5, CA-6
- Arquivos: `app/agent_runtime/replies.py` (textos de handoff, recusa de
  humano, esclarecimento, sociais por `social_kind`), `app/ai/instant_responses.py`
  (passa a delegar), `app/conversations/pipeline.py` (usa `replies`),
  `tests/test_agent_replies.py`.
- [ ] **Red**: `test_replies_social_kinds_cover_all_values`.
- [ ] **Green**: implementação sem mudar textos atuais.
- [ ] **Commit**: `refactor(runtime): respostas fixas em módulo único`

### T5 — Runtime: guardrails pré, planner, executor

- Critérios cobertos: CA-4, CA-5, CA-6, CA-7, CA-9, CA-10
- Arquivos: `app/agent_runtime/runtime.py`, `app/agent_runtime/capabilities.py`
  (`AgentTurnContext.planner`), `tests/test_agent_runtime_router.py`.
- [ ] **Red**: `test_explicit_human_request_skips_planner`,
      `test_human_offer_reply_accept_and_decline`,
      `test_social_route_answers_without_model`,
      `test_catalog_route_calls_lookup_with_sort`,
      `test_answer_route_uses_retrieval_query`,
      `test_deterministic_mode_unchanged` (roda um turno nos dois modos com
      planner indisponível e compara resultados).
- [ ] **Green**: implementação.
- [ ] **Refactor**: `_execute_route(context, decision)` com um método por
      rota.
- [ ] **Commit**: `feat(runtime): roteamento por planner atrás de flag`

### T6 — V2 consome `scheduling_signal`

- Critérios cobertos: CA-8
- Arquivos: `app/agent_runtime/scheduling.py`, `tests/test_scheduling_agent_v2_runtime.py`.
- [ ] **Red**: `test_disabled_appointments_with_create_signal_calls_human`,
      `test_info_operation_goes_to_knowledge`,
      `test_signal_fills_memory_before_specialist`,
      `test_detectors_skipped_when_planner_present`.
- [ ] **Green**: implementação.
- [ ] **Commit**: `feat(scheduling): sinais do planner na V2`

### T7 — Engine recebe consultas do planner

- Critérios cobertos: CA-7, CA-9
- Arquivos: `app/ai/engine.py` (`retrieval_query`, `catalog_query`;
  `answer_if_instant` e guardrail regex condicionados ao modo),
  `tests/test_ai_playground.py`.
- [ ] **Red**: `test_engine_uses_planner_queries_when_provided`.
- [ ] **Green**: implementação.
- [ ] **Commit**: `feat(ai): engine com consultas do planner`

### T8 — Pipeline e oferta de humano

- Critérios cobertos: CA-5
- Arquivos: `app/conversations/pipeline.py`, `tests/test_conversation_pipeline.py`.
- [ ] **Red**: `test_pipeline_delegates_human_offer_to_planner_in_llm_mode`,
      `test_pipeline_keeps_regex_offer_handling_in_deterministic_mode`.
- [ ] **Green**: implementação.
- [ ] **Commit**: `feat(conversations): oferta de humano decidida pelo planner`

### T9 — Telemetria

- Critérios cobertos: CA-11
- Arquivos: `app/ai/models.py` (`AIUsageOrigin.ROUTER`), `app/agent_runtime/planner.py`
  (usa `usage.start/succeed/fail`), `tests/test_ai_usage.py`.
- [ ] **Red**: `test_router_call_is_recorded_with_origin_router`.
- [ ] **Green**: implementação.
- [ ] **Commit**: `feat(ai): telemetria do planner`

### T10 — Casos do roteador

- Critérios cobertos: CA-12
- Arquivos: `scripts/convert_intent_cases.py` (temporário),
  `evaluations/router_cases.json`, `tests/test_router_cases.py`.
- [ ] **Red**: `test_router_cases_file_is_valid_and_has_minimums`,
      `test_each_route_reaches_expected_capability_with_fake_planner`.
- [ ] **Green**: converter 50 frases; escrever ≥ 30 casos com estado;
      apagar o script de conversão no mesmo commit.
- [ ] **Commit**: `test(runtime): casos versionados do roteador`

### T11 — Avaliação com modelo real

- Critérios cobertos: CA-13
- Arquivos: `scripts/evaluate_router.py`, `Makefile`
  (`local-eval-router`), `tests/test_evaluate_router_script.py`.
- [ ] **Red**: `test_script_reports_accuracy_latency_and_fallback_with_fake_provider`.
- [ ] **Green**: implementação com `--provider fake|ollama`, `--json`,
      `--group`, `--id`.
- [ ] **Commit**: `feat(scripts): avaliação do roteador`

### T12 — Debug

- Critérios cobertos: CA-14
- Arquivos: `scripts/debug_agent_message.py`.
- [ ] Passo manual com `AGENT_ROUTER=llm` e provider real.
- [ ] **Commit**: `chore(scripts): debug imprime decisão do planner`

### T13 — Documentação

- Critérios cobertos: CA-15
- Arquivos: `docs/features/CONVERSATION_FLOW.md`, `docs/ARCHITECTURE.md`,
  `docs/backend/TECNICO.md`, `docs/backend/MAPA.md`, `.env.example`,
  `docs/STATE.md` (meta de troca do default), `docs/HISTORY.md`.
- [ ] **Commit**: `docs: roteador por inferência fase 1`

## Desvios do plano

## Verificação final

| Verificação | Comando | Resultado | Data |
|---|---|---|---|
| Lint | `ruff check .` | | |
| Testes | `pytest -q` | | |
| Schema | `alembic check` | | |
| Avaliação | `make local-eval-router` (3 execuções) | acurácia / p95 / fallback | |

| Critério | Evidência | Resultado |
|---|---|---|
| CA-1 | `test_agent_planner.py` (schema + parse) | |
| CA-2 | `test_plan_turn_fallback_*`, `test_deterministic_mode_unchanged` | |
| CA-3 | `test_low_confidence_becomes_clarify_keeping_fields` | |
| CA-4 | `test_explicit_human_request_skips_planner` | |
| CA-5 | `test_human_offer_reply_accept_and_decline`, pipeline (2) | |
| CA-6 | `test_social_route_answers_without_model` | |
| CA-7 | `test_catalog_route_calls_lookup_with_sort`, `test_engine_uses_planner_queries_when_provided` | |
| CA-8 | V2 (4 testes) | |
| CA-9 | `test_answer_route_uses_retrieval_query` | |
| CA-10 | suíte inteira verde no default | |
| CA-11 | `test_router_call_is_recorded_with_origin_router` | |
| CA-12 | `test_router_cases.py` | |
| CA-13 | `test_evaluate_router_script.py` + execução manual | |
| CA-14 | passo manual T12 | |
| CA-15 | revisão manual | |

## Encerramento

- [ ] `docs/STATE.md` (inclui resultado do eval e meta)
- [ ] documento da funcionalidade
- [ ] `docs/API.md` (sem mudança)
- [ ] `docs/backend/MAPA.md`
- [ ] `docs/ROADMAP.md`
- [ ] entrada em `docs/HISTORY.md`
- [ ] merge em `main` e branch apagada
- [ ] `docs/planning/QUADRO.md` atualizado
