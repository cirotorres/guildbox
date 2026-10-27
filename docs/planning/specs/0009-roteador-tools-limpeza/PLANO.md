# 0009 — Plano de execução

| Campo | Valor |
|---|---|
| Spec | [SPEC.md](SPEC.md) |
| Branch | `feat/0009-roteador-tools-limpeza` |
| Iniciado em | 2026-10-27 (após o gate da 0008) |
| Concluído em | 2026-10-27 (verde na branch de refatoração, sem merge) |

Pré-condição registrada no QUADRO: meta da 0008 atingida (3 execuções de
`make local-eval-router` anexadas em `docs/STATE.md`).

## Baseline

| Verificação | Comando | Resultado | Data |
|---|---|---|---|
| Lint | `ruff check .` | All checks passed! | 2026-10-27 |
| Testes | `pytest -q` | 689 passed (fim da 0008, `92ddc08`) | 2026-10-27 |
| Schema | `alembic check` | limpo em `d7e8f9a0b1c2` | 2026-10-27 |
| Avaliação | `evaluate_router.py` (3 execuções, `381b416`) | meta atingida nas 3 (ver PLANO da 0008 e `STATE.md`) | 2026-10-27 |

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
- [x] **Red**: `test_chat_sends_tools_and_parses_tool_calls`,
      `test_chat_without_tool_calls_returns_content`.
- [x] **Green**: implementação.
- [x] **Commit**: `feat(ai): tools no provider`

### T2 — Definição das ferramentas

- Critérios cobertos: CA-2, CA-3
- Arquivos: `app/agent_runtime/tools.py` (schemas Pydantic → JSON schema
  das 5 ferramentas; `execute_tool(context, call) -> ToolResult`),
  `tests/test_agent_tools.py`.
- [x] **Red**: `test_tool_schemas_are_valid_and_named`,
      `test_execute_lookup_catalog_returns_items`,
      `test_execute_open_scheduling_and_request_human_end_turn`.
- [x] **Green**: implementação reutilizando o executor da 0008.
- [x] **Commit**: `feat(runtime): ferramentas do agente`

### T3 — Modo `tools` no runtime

- Critérios cobertos: CA-2, CA-3, CA-5
- Arquivos: `app/agent_runtime/runtime.py`, `app/core/config.py`
  (`agent_router_max_tool_rounds`), `tests/test_agent_runtime_tools.py`.
- [x] **Red**: `test_tools_mode_price_question_two_calls`,
      `test_tools_mode_open_scheduling_hands_to_v2_same_turn`,
      `test_tools_mode_respects_max_rounds`.
- [x] **Green**: implementação.
- [x] **Commit**: `feat(runtime): planejamento e resposta em uma chamada`

### T4 — Fallback quando o modelo não suporta `tools`

- Critérios cobertos: CA-4
- Arquivos: `app/agent_runtime/runtime.py`, testes.
- [x] **Red**: `test_tools_unsupported_falls_back_to_llm_with_warning`.
- [x] **Green**: implementação.
- [x] **Commit**: `feat(runtime): fallback de tools para planner`

### T5 — Default `llm`

- Critérios cobertos: CA-9
- Arquivos: `app/core/config.py`, `.env.example`, `tests/conftest.py`
  (fixture `fake_planner` autouse quando `AGENT_ROUTER=llm`).
- [x] **Red**: suíte com default novo falha onde depende do roteador antigo.
- [x] **Green**: fixtures e ajustes.
- [x] **Commit**: `feat(config): roteador llm como padrão`

### T6 — Remoção: camadas de intenção

- Critérios cobertos: CA-6, CA-7
- Arquivos: remover `intent_embeddings.py`, `intent_classifier.py`,
  `ai/instant_responses.py`, `evaluations/intent_cases_50.json`,
  `tests/test_intent_evaluation_cases.py`, `tests/test_agent_intent_classifier.py`,
  `tests/test_ai_instant_responses.py`, `scripts/evaluate_intents.py`;
  criar `agent_runtime/guardrails.py` com `normalize_message` e
  `HUMAN_PATTERNS`; `Settings` sem `intent_*`; `Makefile` sem
  `local-eval-intents`.
- [x] **Red**: `tests/test_architecture_cleanup.py::test_intent_modules_absent`.
- [x] **Green**: remoção.
- [x] **Commit**: `refactor(runtime): remove camadas determinísticas de intenção`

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
- [x] **Red**: `test_architecture_cleanup.py::test_scheduling_v1_absent`;
      cenários V2 reescritos falham antes da reescrita do código onde a V2
      ainda dependia dos detectores.
- [x] **Green**: remoção e reescrita.
- [x] **Commit**: `refactor(scheduling): V2 como único motor conversacional`

### T8 — Remoção: heurísticas de retrieval e pipeline

- Critérios cobertos: CA-6
- Arquivos: `ai/retrieval.py` (boosts/termos), `conversations/pipeline.py`
  (regex de oferta de humano), `ai/provider.py` (`complete`,
  `_CHAT_SYSTEM_MESSAGE`), chamadores da V2 passam a `chat`.
- [x] **Red**: `test_architecture_cleanup.py::test_retrieval_and_pipeline_heuristics_absent`.
- [x] **Green**: remoção.
- [x] **Commit**: `refactor(ai): remove heurísticas de roteamento`

### T9 — Remoção: schema

- Critérios cobertos: CA-8
- Arquivos: migration `<rev>_drop_onboarding_templates.py`
  (drop `knowledge_onboarding_templates`, drop `runs.template_id`),
  `knowledge/models.py`.
- [x] **Red**: `tests/test_schema_0009.py::test_templates_table_absent`.
- [x] **Green**: migration; `alembic check`.
- [x] **Commit**: `feat(schema): remove tabela morta de templates`

### T10 — Teste de arquitetura e contagem

- Critérios cobertos: CA-6, CA-7, CA-10
- Arquivos: `tests/test_architecture_cleanup.py` (consolidado),
  `docs/HISTORY.md` (linhas removidas via `git diff --stat main..HEAD -- backend/app`).
- [x] **Green**: todos os `test_*_absent` verdes; `Settings` já usa
      `extra="ignore"`, então variáveis removidas no ambiente são ignoradas;
      `test_settings_ignore_removed_vars` apenas fixa isso.
- [x] **Commit**: `test: arquitetura sem roteador determinístico`

### T11 — Documentação

- Critérios cobertos: CA-11
- Arquivos: `docs/features/CONVERSATION_FLOW.md`, `docs/features/SCHEDULING.md`,
  `docs/features/SCHEDULING_AGENT_V2.md`, `docs/backend/TECNICO.md`,
  `docs/backend/MAPA.md`, `docs/ARCHITECTURE.md`, `.env.example`,
  `docs/STATE.md`, `docs/HISTORY.md`.
- [x] **Commit**: `docs: roteador por inferência fase 2`

## Desvios do plano

- **Ordem dos blocos de remoção** (pedido do executor do Ciclo 2: substituto
  verde antes de cada remoção, um commit por bloco, suíte completa entre
  eles): T1 → T2 → T3+T4 → T5 → **E5** → remoção do roteador determinístico →
  T7 (agenda V1) → T6 (intenção) → T8 (heurísticas/`complete`) → T9 (schema)
  → T10 → avaliação no modo tools → T11.
- **T3 + T4 num commit (`00ad22c`)**: o fallback `tools_unsupported` é parte do
  mesmo laço de rodadas. RED confirmado contra o runtime anterior (7 falhas).
- **Falhas além de "does not support tools"** (timeout, HTTP) no modo tools
  também caem no `llm` no mesmo turno (`router_fallback:<código>`); a SPEC só
  exigia o caso de tools sem suporte.
- **`reply_human_offer` também é terminal** (o resultado encerra o turno com
  handoff ou recusa), além de `request_human` e `open_scheduling`;
  `open_scheduling` com `operation=info` não é terminal (vira busca no
  conhecimento).
- **E5 (fallback final)**: falha do planner → `PLANNER_FAILURE_MESSAGE`, sem
  modelo principal nem agenda; a mensagem indica "quero falar com um
  atendente", que casa com `HUMAN_PATTERNS` antes do planner. Os testes da
  0008 que fixavam o fallback para o determinístico foram substituídos.
- **T5 (default `llm`)**: `Settings`/`.env.example` mudaram na T5, mas o
  `conftest` só passou a `llm` (com planner fake padrão `answer`) no commit
  que removeu o roteador determinístico, para cada commit ficar verde.
- **Remoção do roteador determinístico** levou junto o que só existia para
  ele: leitura regex da oferta de humano no pipeline e em
  `agent_runtime/human_offer.py` (prevista na T8), resposta instantânea e
  guardrail regex de agenda no engine, `planner_routed`. O Playground passa a
  usar sempre o planner.
- **T7**: `AppointmentCapabilityV2.handle` sem `context.planner` devolve
  `None`; detectores removidos conforme a SPEC; a memória vem do
  `scheduling_signal` (`_apply_planner_signal`). `list_schedulable_services_for_agent`,
  `deduplicate_schedulable_services_by_name` e `get_active_draft_for_conversation`
  ficaram sem uso e saíram do repositório (serviços vêm do `lookup` desde a
  0006). `normalize_text` foi para `slots.py`; mensagens de agenda para
  `replies.py`. O teste de slots de `test_scheduling_core_units.py` foi
  preservado em `test_scheduling_slots.py`.
- **Testes da V1 removidos pelo pipeline** (13): criação após confirmação,
  agradecimento após agendamento, rascunho aberto com detalhes, simulação por
  RAG, frase única, extractor opcional, profissional + horário, outro
  agendamento, status do cliente, desistência do rascunho, lembrete por
  saudação, pausa por assunto fora, regex da oferta no modo deterministic. O
  fluxo de criação foi reescrito contra a V2 com planner fake
  (`test_pipeline_books_appointment_with_v2_and_planner`); status,
  cancelamento, seleção por profissional e horário e períodos seguem cobertos
  em `test_scheduling_agent_v2_runtime.py`.
- **Autocorreção (V2)**: `_extract_period("… amanhã à tarde")` devolvia
  `manha` ("amanha" contém "manha") e sobrescrevia o período do planner
  (RED com 3 falhas; correção por limite de palavra).
- **T8**: dois testes que fixavam heurísticas removidas saíram
  (`…understands_business_hours_as_funcionamento`,
  `…prioritizes_scheduling_faq_over_institutional`); sinônimos seguem
  cobertos pelo índice semântico. O especialista V2 passou a `chat` com o
  mesmo prompt. `ollama_smoke.py` imprimia `AICompletion.strip()` (bug antigo,
  corrigido ao migrar para `chat`).
- **T10 escrito depois das remoções**: RED comprovado rodando o teste contra a
  exportação do commit `279902a` (26 falhas).
- **Avaliação no modo tools**: `evaluate_router.py --mode tools` (novo)
  compara a ferramenta escolhida com a rota esperada. Primeira medição 54 %:
  o provedor não impõe o schema das ferramentas e o modelo inventava valores
  e perguntava dados da agenda em vez de chamar `open_scheduling`. Descrições
  com valores aceitos e instruções mais claras: 85 %. O modo tools segue
  opt-in (abaixo do planner).
- **`make local-eval-router --mode tools`** não é sintaxe válida do make; o
  equivalente é `make local-eval-router ARGS='--mode tools'`. Como na 0008, as
  avaliações rodaram o script direto pela venv desta worktree (o container de
  dev monta outra worktree), com a chave de desenvolvimento do `env.dev` só no
  ambiente do processo.
- **CA-10**: linhas em `backend/app` na 0009 (`92ddc08..HEAD`): −3.556 /
  +750 (líquido −2.806); só os blocos de remoção (`279902a..HEAD`): −3.498 /
  +88.

## Verificação final

| Verificação | Comando | Resultado | Data |
|---|---|---|---|
| Lint | `ruff check .` | All checks passed! | 2026-10-27 |
| Testes | `pytest -q` | 618 passed, 0 failed (309,9 s) | 2026-10-27 |
| Schema | `alembic check` | limpo; head `e1f2a3b4c5d6`; upgrade/downgrade/upgrade ensaiado | 2026-10-27 |
| Frontend | `npm run lint && npm test -- --run && npm run build` | 0 erros (2 avisos antigos); 22 arquivos, 79 passed; build ok | 2026-10-27 |
| Avaliação `llm` | `evaluate_router.py --json` (gpt-oss:120b, think=low) | convertidas 100 %; estado 100 %; p95 1.434 ms; fallback 0 % | 2026-10-27 |
| Avaliação `tools` | `evaluate_router.py --mode tools --json` (gpt-oss:120b) | convertidas 86 %; estado 86,1 %; p95 1.741 ms; fallback 0 % (opt-in) | 2026-10-27 |

| Critério | Evidência | Resultado |
|---|---|---|
| CA-1 | `test_ai_provider.py` (2) | verde (+ HTTP 400 → AIProviderToolsUnsupportedError) |
| CA-2 | `test_tools_mode_price_question_two_calls` | verde |
| CA-3 | `test_tools_mode_open_scheduling_hands_to_v2_same_turn`, `test_execute_open_scheduling_and_request_human_end_turn` | verde |
| CA-4 | `test_tools_unsupported_falls_back_to_llm_with_warning` | verde |
| CA-5 | `test_tools_mode_respects_max_rounds` | verde |
| CA-6 | `test_architecture_cleanup.py` | verde (28 testes; RED contra `279902a`) |
| CA-7 | `test_architecture_cleanup.py::test_settings_ignore_removed_vars` | verde |
| CA-8 | `test_schema_0009.py` + `alembic check` | verde (`test_schema_0009.py`, migration `e1f2a3b4c5d6`) |
| CA-9 | suíte verde com default `llm`; eval nos dois modos | verde: suíte com `llm` padrão e planner fake; avaliação real nos dois modos |
| CA-10 | `HISTORY.md` | `HISTORY.md`: −3.556/+750 em `backend/app` |
| CA-11 | revisão manual | `CONVERSATION_FLOW.md`, `SCHEDULING.md`, `SCHEDULING_AGENT_V2.md`, `TECNICO.md`, `MAPA.md`, `ARCHITECTURE.md`, `.env.example`, `STATE.md`, `HISTORY.md` |

## Encerramento

- [x] `docs/STATE.md`
- [x] documentos da funcionalidade
- [x] `docs/API.md` (sem mudança de contrato)
- [x] `docs/backend/MAPA.md`
- [x] `docs/ROADMAP.md` (sem item próprio)
- [x] entrada em `docs/HISTORY.md`
- [ ] merge em `main` e branch apagada (fora desta operação: NO MERGE)
- [x] `docs/planning/QUADRO.md` atualizado
