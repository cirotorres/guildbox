# 0005 — Plano de execução

| Campo | Valor |
|---|---|
| Spec | [SPEC.md](SPEC.md) |
| Branch | `feat/0005-prompt-e-contexto` |
| Iniciado em | 2026-10-27 |
| Concluído em | 2026-10-27 (verde na branch de refatoração, sem merge) |

## Baseline

| Verificação | Comando | Resultado | Data |
|---|---|---|---|
| Lint | `ruff check .` | All checks passed! | 2026-10-27 |
| Testes | `pytest -q` | 512 passed, 0 failed (HEAD `7cc473b`, bancos `guildbox_oak_c2*`) | 2026-10-27 |
| Schema | `alembic check` | limpo em `ba8b08f2edcc` | 2026-10-27 |

Convenção dos passos **Red**: quando a tarefa não indicar outro comando, o
comando é `pytest -q <arquivo_de_teste>` e a falha esperada é
`ImportError`/`AttributeError` para símbolo ainda inexistente ou
`AssertionError` quando o comportamento muda (nesta spec, a maioria: o teste
antigo passa a esperar o novo comportamento e falha antes da mudança).
Tarefas sem linha **Refactor** não preveem refatoração.

## Ordem

```text
T1 provider.chat ─ T2 build_agent_messages ─ T3 search_knowledge ─ T4 engine ─ T5 validator leak ─ T6 telemetria ─ T7 pipeline warnings ─ T8 debug script ─ T9 frontend avisos ─ T10 docs
```

## Testes existentes que mudam

Listar no início da implementação e confirmar um a um (TDD: cada um vira
Red antes de alterar o código):

| Teste atual | Destino |
|---|---|
| `test_ai_playground.py::test_playground_uses_strong_faq_without_calling_model` | substituído por `test_playground_rewrites_strong_faq_with_model` |
| `test_ai_playground.py::test_playground_answers_business_hours_faq_with_vcs_without_calling_model` | passa a esperar 1 chamada ao modelo |
| `test_ai_playground.py::test_playground_uses_institutional_faq_for_company_overview` | reescrito: Perfil na Ficha, sem FAQ sintética |
| `test_ai_playground.py::test_playground_uses_vector_documents_only_as_fallback` | reescrito: documentos sempre buscados e mesclados |
| `test_ai_playground.py::test_playground_offers_human_when_model_admits_missing_information` | mantido |
| `test_conversation_pipeline.py::*history*` | histórico como turnos; asserções sobre o prompt mudam para `messages` |
| `test_ai_provider.py` | `chat` em vez de `complete` |

## Tarefas

### T1 — `AIProvider.chat` com `messages` e `format`

- Critérios cobertos: CA-1
- Arquivos: `app/ai/provider.py` (`ChatMessage`, `chat`, `complete` como
  wrapper), `tests/test_ai_provider.py`.
- [x] **Red**: `test_chat_sends_messages_in_order_and_format_only_when_requested`,
      `test_chat_empty_content_raises`.
- [x] **Green**: implementação.
- [x] **Commit**: `feat(ai): provider.chat com mensagens e format`

### T2 — `build_agent_messages`

- Critérios cobertos: CA-2, CA-3, CA-4
- Arquivos: `app/ai/context_builder.py` (nova função; remover
  `build_agent_context`, `build_playground_context`), `app/companies/profile.py`
  (`render_profile_text(profile, excluded)`), `tests/test_context_builder.py`.
- [x] **Red**: `test_system_contains_agent_and_company_identity`,
      `test_system_omits_excluded_profile_fields_and_empty_profile`,
      `test_history_becomes_user_assistant_turns`,
      `test_truncation_emits_block_warning` (orçamento 6000, blocos grandes).
- [x] **Green**: implementação com partilha 35/25/40.
- [x] **Refactor**: `behavior_lines` da 0003 reutilizada.
- [x] **Commit**: `feat(ai): prompt em system/history/user com ficha da empresa`

### T3 — `search_knowledge` unificado

- Critérios cobertos: CA-5, CA-10
- Arquivos: `app/ai/retrieval.py` (nova função; remover boosts
  institucionais; `rules` removido), `tests/test_vector_retrieval.py`,
  `tests/test_structured_knowledge.py`.
- [x] **Red**: `test_search_knowledge_merges_documents_even_with_weak_faq`,
      `test_policy_wins_tie_against_faq`,
      `test_embedding_failure_degrades_to_lexical_with_warning`,
      `test_embedding_failure_without_lexical_raises`.
- [x] **Green**: implementação.
- [x] **Commit**: `feat(ai): busca unificada de conhecimento`

### T4 — Engine

- Critérios cobertos: CA-6, CA-7, CA-8
- Arquivos: `app/ai/engine.py`, `tests/test_ai_playground.py`.
- [x] **Red**: `test_playground_rewrites_strong_faq_with_model`,
      `test_provider_down_with_strong_faq_answers_faq_literally`,
      `test_no_evidence_with_profile_calls_model_with_ficha`,
      `test_no_evidence_without_profile_offers_human_without_model`.
- [x] **Green**: implementação; `_direct_faq_answer` vira
      `_faq_literal_fallback`, chamado só no `except` do provedor.
- [x] **Commit**: `feat(ai): modelo sempre escreve; faq literal só em fallback`

### T5 — `leak_check`

- Critérios cobertos: CA-9
- Arquivos: `app/ai/validator.py`, `tests/test_ai_validator.py`.
- [x] **Red**: `test_leak_check_replaces_answer_containing_never_promise`,
      `test_leak_check_ignores_short_items`.
- [x] **Green**: implementação.
- [x] **Commit**: `feat(ai): detecção de vazamento de instrução`

### T6 — Telemetria

- Critérios cobertos: CA-11
- Arquivos: `app/ai/models.py`, `app/ai/usage.py`, migration
  `<rev>_ai_usage_prompt_metrics.py`, `tests/test_ai_usage.py`.
- [x] **Red**: `test_usage_records_prompt_characters_and_evidence_count`.
- [x] **Green**: implementação.
- [x] **Commit**: `feat(ai): métricas de prompt no uso`

### T7 — Pipeline persiste avisos novos

- Critérios cobertos: CA-4
- Arquivos: `app/conversations/pipeline.py`, `tests/test_conversation_pipeline.py`.
- [x] **Red**: `test_pipeline_persists_context_truncated_warning`.
- [x] **Green**: implementação.
- [x] **Commit**: `feat(conversations): persiste avisos de contexto`

### T8 — Script de debug

- Critérios cobertos: CA-13
- Arquivos: `scripts/debug_agent_message.py`.
- [x] Passo manual: `make local-debug-agent-message MESSAGE="vocês têm estacionamento?"` imprime fontes e blocos do system.
- [x] **Commit**: `chore(scripts): debug imprime fontes e system`

### T9 — Frontend: avisos legíveis no Playground

- Critérios cobertos: CA-15
- Arquivos: `src/pages/AgentPlaygroundPage.tsx`,
  `src/test/specs/app/AgentPlaygroundPage.test.tsx`.
- [x] **Red**: "traduz códigos de aviso conhecidos".
- [x] **Green**: mapa de códigos → texto.
- [x] **Commit**: `feat(frontend): avisos do playground legíveis`

### T10 — Documentação

- Critérios cobertos: CA-14
- Arquivos: `docs/features/CONVERSATION_FLOW.md`,
  `docs/features/KNOWLEDGE_ONBOARDING_AND_RAG.md`, `docs/ARCHITECTURE.md`,
  `docs/PRODUCT.md` (regra 14), `backend/.env.example`, `docs/STATE.md`,
  `docs/HISTORY.md`.
- [x] **Commit**: `docs: prompt e contexto`

## Desvios do plano

- **Branch/worktree:** executada na worktree isolada do Ciclo 2
  (`hfi/…/oak`), linha contínua a partir do HEAD da R1 (`7cc473b`); não em
  `feat/0005-…` (guia mestre §2/§6: uma branch única, separação por commits).
- **T3 + T4 num commit (`fe3319f`):** `search_knowledge` remove o campo
  `rules`, que o engine antigo lia; separar deixaria um commit vermelho.
- **`build_agent_context`/`build_playground_context` removidos na T4**, não
  na T2: a T2 adicionou o builder novo sem quebrar o engine antigo.
- **Assinatura de `build_agent_messages`:** ganhou `company_name` opcional
  para a identidade quando o Perfil não tem `public_name`;
  `budgets` é `ContextBudgets.from_total(AI_CONTEXT_MAX_CHARACTERS)`.
- **Ficha da Empresa:** a Ficha vai no `system`; as seções do Perfil
  continuam podendo aparecer como fonte (`company_profile`) quando casam com
  a pergunta, o que mantém a rastreabilidade das fontes.
- **T7 sem RED observável:** o pipeline já gravava `result.warnings` em
  `warning_codes`; o aviso chegou com a T4. Teste mantido como guarda.
- **T9:** o teste ficou em `src/test/specs/pages/AgentPlaygroundPage.test.tsx`
  (convenção atual do repositório; não existe `specs/app/`). O mapa de avisos
  foi para `features/agents/playgroundWarnings.ts` para não exportar
  função de um arquivo de página (regra `react-refresh`).
- **T8/CA-13:** `make local-debug-agent-message` executa dentro do container
  `api` do Docker de dev, que nesta máquina monta **outra** worktree. O
  passo manual rodou o script direto pela venv desta worktree, contra o banco
  de dev isolado `guildbox_oak_c2` com a barbearia demo
  (`seed_barbershop_knowledge_demo.py`).
- **Testes substituídos por comportamento removido pela SPEC** (cada um
  reescrito para o comportamento novo, nenhum apagado sem substituto):
  `test_playground_uses_strong_faq_without_calling_model` →
  `test_playground_rewrites_strong_faq_with_model`;
  `…business_hours_faq_with_vcs_without_calling_model` →
  `…_through_model` (1 chamada);
  `test_playground_uses_institutional_faq_for_company_overview` →
  `test_no_evidence_with_profile_calls_model_with_ficha`;
  `test_playground_uses_vector_documents_only_as_fallback` →
  `test_playground_always_merges_vector_documents`;
  `test_playground_without_evidence_admits_unknown_without_calling_chat` →
  `test_no_evidence_without_profile_offers_human_without_model`;
  `test_structured_search_returns_policies_in_rules_not_evidence` →
  `…_returns_policies_as_evidence`; em
  `test_profile_sources_are_found_lexically_before_reindex` saiu a asserção
  do reforço institucional ("Me fale sobre a empresa"), coberta agora pela
  Ficha; `test_pipeline_persists_ai_response_and_uses_recent_history` passa a
  esperar 2 chamadas e o histórico como turnos;
  `test_prompt_contains_never_promise_line` verifica o `system`.
- Os fakes de provider dos testes de Playground/pipeline implementam `chat`;
  os de V2/extractor/classificador seguem com `complete` (chamadores
  inalterados até a 0009).
- **Ambiente:** bancos `guildbox_oak_c2`/`guildbox_oak_c2_test` (cópias dos
  `guildbox_oak_r1*` da R1, que estavam no head) por variável de ambiente;
  `.env` sem mudança.

## Verificação final

| Verificação | Comando | Resultado | Data |
|---|---|---|---|
| Lint | `ruff check .` | All checks passed! | 2026-10-27 |
| Testes | `pytest -q` | 531 passed, 0 failed (392,9 s) | 2026-10-27 |
| Schema | `alembic check` | limpo em `c5d1e2f3a4b5`; downgrade -1/upgrade ensaiado | 2026-10-27 |
| Frontend | `npm run lint && npm test -- --run && npm run build` | 0 erros (2 avisos antigos); 21 arquivos, 78 passed; build ok | 2026-10-27 |

| Critério | Evidência | Resultado |
|---|---|---|
| CA-1 | `test_ai_provider.py` (2) | verde (RED: `AttributeError` sem `chat`) |
| CA-2 | `test_context_builder.py::test_system_*` | verde |
| CA-3 | `test_history_becomes_user_assistant_turns` | verde |
| CA-4 | `test_truncation_emits_block_warning`, `test_pipeline_persists_context_truncated_warning` | verde |
| CA-5 | `test_search_knowledge_merges_documents_even_with_weak_faq`, `test_policy_wins_tie_against_faq` | verde (`test_vector_retrieval.py`) |
| CA-6 | `test_playground_rewrites_strong_faq_with_model` | verde |
| CA-7 | `test_provider_down_with_strong_faq_answers_faq_literally` | verde |
| CA-8 | `test_no_evidence_*` (2) | verde (`test_ai_playground.py`) |
| CA-9 | `test_ai_validator.py` | verde (+ `test_model_answer_leaking_never_promise_offers_human`) |
| CA-10 | `test_embedding_failure_*` (2) | verde |
| CA-11 | `test_ai_usage.py` | verde (sucesso e falha) |
| CA-12 | `grep` por símbolos removidos vazio; `ruff` | `grep` vazio em `app/` e `scripts/`; ruff limpo |
| CA-13 | passo manual T8 | executado: fontes, avisos e blocos do system impressos sem chamar o modelo |
| CA-14 | revisão manual (inclui `PRODUCT.md`) | `CONVERSATION_FLOW.md`, `KNOWLEDGE_ONBOARDING_AND_RAG.md`, `ARCHITECTURE.md`, `PRODUCT.md` (regra 14), `.env.example`, `API.md`, `STATE.md`, `HISTORY.md`, `ROADMAP.md`, `MAPA.md` |
| CA-15 | `AgentPlaygroundPage.test.tsx` | verde (`src/test/specs/pages/AgentPlaygroundPage.test.tsx`) |

## Encerramento

- [x] `docs/STATE.md`
- [x] documento da funcionalidade
- [x] `docs/API.md` (sem mudança de contrato; registrar avisos novos)
- [x] `docs/backend/MAPA.md`
- [x] `docs/ROADMAP.md` (K6 concluído)
- [x] entrada em `docs/HISTORY.md`
- [ ] merge em `main` e branch apagada (fora desta operação: NO MERGE)
- [x] `docs/planning/QUADRO.md` atualizado
