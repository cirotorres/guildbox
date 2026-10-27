# 0008 — Plano de execução

| Campo | Valor |
|---|---|
| Spec | [SPEC.md](SPEC.md) |
| Branch | `feat/0008-roteador-inferencia-f1` |
| Iniciado em | 2026-10-27 |
| Concluído em | 2026-10-27 (verde na branch de refatoração, sem merge; meta atingida) |

## Baseline

| Verificação | Comando | Resultado | Data |
|---|---|---|---|
| Lint | `ruff check .` | All checks passed! | 2026-10-27 |
| Testes | `pytest -q` | 561 passed (fim da 0006, `1fc0179`) | 2026-10-27 |
| Schema | `alembic check` | limpo em `d7e8f9a0b1c2` | 2026-10-27 |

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
- [x] **Red**: `test_decision_schema_has_additional_properties_false`,
      `test_decision_rejects_unknown_route_and_extra_field`.
- [x] **Green**: modelos Pydantic.
- [x] **Commit**: `feat(runtime): contrato do planner`

### T2 — `plan_turn`

- Critérios cobertos: CA-1, CA-2, CA-3
- Arquivos: `app/agent_runtime/planner.py` (`build_planner_messages`,
  `plan_turn`, `PlannerOutcome`), testes.
- [x] **Red**: `test_plan_turn_sends_format_and_parses_decision`,
      `test_plan_turn_fallback_on_timeout_invalid_json_schema_violation`
      (parametrizado), `test_low_confidence_becomes_clarify_keeping_fields`,
      `test_prompt_includes_state_and_catalog_hint`.
- [x] **Green**: implementação.
- [x] **Commit**: `feat(runtime): plan_turn com fallback auditável`

### T3 — Settings e provider do roteador

- Critérios cobertos: suporte a CA-2, CA-10
- Arquivos: `app/core/config.py` (`agent_router*`), `app/ai/provider.py`
  (`build_router_provider`), `.env.example`, `tests/test_ai_provider.py`.
- [x] **Red**: `test_build_router_provider_uses_router_settings_with_fallback_to_ollama_defaults`.
- [x] **Green**: implementação.
- [x] **Commit**: `feat(config): variáveis do roteador`

### T4 — Respostas fixas centralizadas

- Critérios cobertos: CA-5, CA-6
- Arquivos: `app/agent_runtime/replies.py` (textos de handoff, recusa de
  humano, esclarecimento, sociais por `social_kind`), `app/ai/instant_responses.py`
  (passa a delegar), `app/conversations/pipeline.py` (usa `replies`),
  `tests/test_agent_replies.py`.
- [x] **Red**: `test_replies_social_kinds_cover_all_values`.
- [x] **Green**: implementação sem mudar textos atuais.
- [x] **Commit**: `refactor(runtime): respostas fixas em módulo único`

### T5 — Runtime: guardrails pré, planner, executor

- Critérios cobertos: CA-4, CA-5, CA-6, CA-7, CA-9, CA-10
- Arquivos: `app/agent_runtime/runtime.py`, `app/agent_runtime/capabilities.py`
  (`AgentTurnContext.planner`), `tests/test_agent_runtime_router.py`.
- [x] **Red**: `test_explicit_human_request_skips_planner`,
      `test_human_offer_reply_accept_and_decline`,
      `test_social_route_answers_without_model`,
      `test_catalog_route_calls_lookup_with_sort`,
      `test_answer_route_uses_retrieval_query`,
      `test_deterministic_mode_unchanged` (roda um turno nos dois modos com
      planner indisponível e compara resultados).
- [x] **Green**: implementação.
- [x] **Refactor**: `_execute_route(context, decision)` com um método por
      rota.
- [x] **Commit**: `feat(runtime): roteamento por planner atrás de flag`

### T6 — V2 consome `scheduling_signal`

- Critérios cobertos: CA-8
- Arquivos: `app/agent_runtime/scheduling.py`, `tests/test_scheduling_agent_v2_runtime.py`.
- [x] **Red**: `test_disabled_appointments_with_create_signal_calls_human`,
      `test_info_operation_goes_to_knowledge`,
      `test_signal_fills_memory_before_specialist`,
      `test_detectors_skipped_when_planner_present`.
- [x] **Green**: implementação.
- [x] **Commit**: `feat(scheduling): sinais do planner na V2`

### T7 — Engine recebe consultas do planner

- Critérios cobertos: CA-7, CA-9
- Arquivos: `app/ai/engine.py` (`retrieval_query`, `catalog_query`;
  `answer_if_instant` e guardrail regex condicionados ao modo),
  `tests/test_ai_playground.py`.
- [x] **Red**: `test_engine_uses_planner_queries_when_provided`.
- [x] **Green**: implementação.
- [x] **Commit**: `feat(ai): engine com consultas do planner`

### T8 — Pipeline e oferta de humano

- Critérios cobertos: CA-5
- Arquivos: `app/conversations/pipeline.py`, `tests/test_conversation_pipeline.py`.
- [x] **Red**: `test_pipeline_delegates_human_offer_to_planner_in_llm_mode`,
      `test_pipeline_keeps_regex_offer_handling_in_deterministic_mode`.
- [x] **Green**: implementação.
- [x] **Commit**: `feat(conversations): oferta de humano decidida pelo planner`

### T9 — Telemetria

- Critérios cobertos: CA-11
- Arquivos: `app/ai/models.py` (`AIUsageOrigin.ROUTER`), `app/agent_runtime/planner.py`
  (usa `usage.start/succeed/fail`), `tests/test_ai_usage.py`.
- [x] **Red**: `test_router_call_is_recorded_with_origin_router`.
- [x] **Green**: implementação.
- [x] **Commit**: `feat(ai): telemetria do planner`

### T10 — Casos do roteador

- Critérios cobertos: CA-12
- Arquivos: `scripts/convert_intent_cases.py` (temporário),
  `evaluations/router_cases.json`, `tests/test_router_cases.py`.
- [x] **Red**: `test_router_cases_file_is_valid_and_has_minimums`,
      `test_each_route_reaches_expected_capability_with_fake_planner`.
- [x] **Green**: converter 50 frases; escrever ≥ 30 casos com estado;
      apagar o script de conversão no mesmo commit.
- [x] **Commit**: `test(runtime): casos versionados do roteador`

### T11 — Avaliação com modelo real

- Critérios cobertos: CA-13
- Arquivos: `scripts/evaluate_router.py`, `Makefile`
  (`local-eval-router`), `tests/test_evaluate_router_script.py`.
- [x] **Red**: `test_script_reports_accuracy_latency_and_fallback_with_fake_provider`.
- [x] **Green**: implementação com `--provider fake|ollama`, `--json`,
      `--group`, `--id`.
- [x] **Commit**: `feat(scripts): avaliação do roteador`

### T12 — Debug

- Critérios cobertos: CA-14
- Arquivos: `scripts/debug_agent_message.py`.
- [x] Passo manual com `AGENT_ROUTER=llm` e provider real.
- [x] **Commit**: `chore(scripts): debug imprime decisão do planner`

### T13 — Documentação

- Critérios cobertos: CA-15
- Arquivos: `docs/features/CONVERSATION_FLOW.md`, `docs/ARCHITECTURE.md`,
  `docs/backend/TECNICO.md`, `docs/backend/MAPA.md`, `.env.example`,
  `docs/STATE.md` (meta de troca do default), `docs/HISTORY.md`.
- [x] **Commit**: `docs: roteador por inferência fase 1`

## Desvios do plano

- **Ordem:** T9 (telemetria) antes de T4, porque `plan_turn` já grava
  `origin=router`; T7 (engine) antes de T5, porque o executor usa os
  parâmetros novos do engine.
- **T1+T2 num commit (`03d9d93`)** com as settings `AGENT_ROUTER_*` e
  `build_router_provider` (o planner depende deles); por isso a T3 não teve
  RED observável e ficou só com o teste do builder e o `.env.example`.
- **T8:** o pipeline deixa de interceptar a oferta de humano no modo `llm` já
  na T5 (necessário para a paridade da CA-2); a T8 só fixou os testes (RED
  não observável).
- **Paridade do fallback (CA-2):** no modo `llm` o pipeline não lê a oferta
  de humano; quando o planner falha, o runtime aplica a mesma leitura regex
  (movida para `agent_runtime/human_offer.py`) antes do roteador
  determinístico. Diferença conhecida: no `deterministic` a oferta é lida
  antes da checagem de horário do Agent; no `llm` (inclusive no fallback),
  depois.
- **`context.intent` no modo `llm`:** derivado da decisão
  (`scheduling` → `APPOINTMENT_*` por operação; `answer/catalog` →
  `BUSINESS_INFO_QUESTION`; demais → `GENERAL`) para a V2, que ainda lê o
  campo (sai na 0009).
- **Playground no modo `llm`:** passa pelo mesmo planner, sem histórico nem
  estado; `scheduling` responde com o guardrail de agenda. Não estava listado
  nas tarefas, mas o Impacto da SPEC pede "Playground exibe router:<rota>".
  Frontend traduz `router:*`, `router_source:*` e `router_fallback:*`.
- **`agent_runtime/guardrails.py`** criado já aqui (pedido explícito de
  humano), para o engine usá-lo sem import circular; a 0009 move
  `HUMAN_PATTERNS`/`normalize_message` para ele.
- **Schema do planner sem `$ref`** (`planner_response_format`), porque os
  provedores nem sempre resolvem referências no `format`.
- **Conversão das 50 frases** (`scripts/convert_intent_cases.py`, apagado no
  commit `26a2ce0`): sociais e identidade → `social` com `social_kind`;
  `human_request` → `human`; `clarification_required`/`appointment_ambiguous`
  → `clarify`; `appointment_create_request` → `scheduling/create`;
  `appointment_status_question` → `scheduling/status` (`cancel` quando a frase
  pede cancelamento); `appointment_info_question` → `scheduling/info`;
  `business_info_question` → `answer`; `general` → `catalog` quando pergunta
  preço/serviços/produtos, senão `answer`.
- **Avaliação real — autocorreções** (sem alterar casos, esperados nem
  metas; nenhuma das execuções exploratórias conta para o gate):
  1. `qwen3.5:4b` (default da SPEC) não existe no Ollama Cloud de
     desenvolvimento (HTTP 404). Modelos testados: `deepseek-v4.1-flash` e
     `minimax-m3.1-flash` (402, fora do plano gratuito), `glm-5.3-flash` (429,
     concorrência), `nemotron-3-nano:30b` (~8 s), `gemma4:31b` (instável com
     `format`), `gpt-oss:20b` (timeouts), `gpt-oss:120b` (escolhido; é também
     o modelo do chat de dev). O risco já estava previsto na SPEC.
  2. Exploratória 1: 27,6 % de `schema_violation`. Causa: o prompt pedia
     `service_text`/`date_text` sem dizer que ficam dentro de
     `scheduling_signal`, e o provedor não impõe o `format` (o modelo também
     escreveu "acknowledgment" e omitiu `confidence`). Correção: contrato JSON
     explícito no prompt, com aninhamento, valores exatos e exemplos que não
     são casos da avaliação. O parser continua rejeitando campos extras
     (CA-1). Os três exemplos de `clarify` que repetiam frases da avaliação
     ("Agenda", "Horário?", "Tem vaga amanhã?") foram retirados.
  3. Exploratória 2: 90 % nas convertidas e p95 2.430 ms. Regras por
     categoria (ambiguidade horário/vaga sem sessão, operações de agenda,
     recusa educada, follow-up de catálogo) e `AGENT_ROUTER_THINK=low` (novo,
     opcional; `think` do Ollama), que baixou o p95 para ~1,4 s.
  4. `PlannerOutcome.error_detail` e `error_detail` no relatório, para
     diagnosticar falhas do provedor.
- **Avaliação fora do container:** `make local-eval-router` executa dentro do
  container `api` do Docker de dev, que nesta máquina monta outra worktree.
  As execuções rodaram `scripts/evaluate_router.py` direto pela venv desta
  worktree, com a `OLLAMA_API_KEY` de desenvolvimento do `env.dev`
  (documentado no handoff do Ciclo 1) injetada só no ambiente do processo.
- **`.env.example`:** `AGENT_ROUTER_MODEL=gpt-oss:120b` e
  `AGENT_ROUTER_THINK=low` (configuração medida); o default em `Settings`
  continua `qwen3.5:4b`, como a SPEC.

## Verificação final

| Verificação | Comando | Resultado | Data |
|---|---|---|---|
| Lint | `ruff check .` | All checks passed! | 2026-10-27 |
| Testes | `pytest -q` | 689 passed, 0 failed (331,5 s) | 2026-10-27 |
| Schema | `alembic check` | limpo em `d7e8f9a0b1c2` (sem migration nesta spec) | 2026-10-27 |
| Frontend | `npm run lint && npm test -- --run && npm run build` | 0 erros; 22 arquivos, 79 passed; build ok | 2026-10-27 |
| Avaliação 1 | `evaluate_router.py --json --check` (`381b416`, gpt-oss:120b, think=low) | convertidas 96,0 %; estado 100 %; p95 1.396 ms; fallback 0,0 % — meta atingida | 2026-10-27 18:41 |
| Avaliação 2 | idem | convertidas 96,0 %; estado 97,2 %; p95 1.427 ms; fallback 0,0 % — meta atingida | 2026-10-27 18:43 |
| Avaliação 3 | idem | convertidas 96,0 %; estado 100 %; p95 1.327 ms; fallback 1,15 % — meta atingida | 2026-10-27 18:44 |

| Critério | Evidência | Resultado |
|---|---|---|
| CA-1 | `test_agent_planner.py` (schema + parse) | verde |
| CA-2 | `test_plan_turn_fallback_*`, `test_deterministic_mode_unchanged` | verde (`test_deterministic_mode_unchanged`, 4 mensagens) |
| CA-3 | `test_low_confidence_becomes_clarify_keeping_fields` | verde (planner e runtime) |
| CA-4 | `test_explicit_human_request_skips_planner` | verde |
| CA-5 | `test_human_offer_reply_accept_and_decline`, pipeline (2) | verde (+ recusa) |
| CA-6 | `test_social_route_answers_without_model` | verde |
| CA-7 | `test_catalog_route_calls_lookup_with_sort`, `test_engine_uses_planner_queries_when_provided` | verde |
| CA-8 | V2 (4 testes) | verde |
| CA-9 | `test_answer_route_uses_retrieval_query` | verde |
| CA-10 | suíte inteira verde no default | verde: suíte inteira (689) com o default `deterministic` |
| CA-11 | `test_router_call_is_recorded_with_origin_router` | verde |
| CA-12 | `test_router_cases.py` | verde (87 casos: 50 convertidos + 37 escritos à mão, 36 com histórico/estado) |
| CA-13 | `test_evaluate_router_script.py` + execução manual | verde + 3 execuções reais (relatórios em `avaliacao/`) |
| CA-14 | passo manual T12 | executado com gpt-oss:120b: `route=catalog`, `confidence=0.96`, `catalog_query.sort=price_asc` |
| CA-15 | revisão manual | `CONVERSATION_FLOW.md`, `ARCHITECTURE.md`, `.env.example`, `TECNICO.md`, `MAPA.md`, `STATE.md` |

## Encerramento

- [x] `docs/STATE.md` (inclui resultado do eval e meta)
- [x] documento da funcionalidade
- [x] `docs/API.md` (sem mudança de contrato)
- [x] `docs/backend/MAPA.md`
- [x] `docs/ROADMAP.md` (sem item próprio)
- [x] entrada em `docs/HISTORY.md`
- [ ] merge em `main` e branch apagada (fora desta operação: NO MERGE)
- [x] `docs/planning/QUADRO.md` atualizado
