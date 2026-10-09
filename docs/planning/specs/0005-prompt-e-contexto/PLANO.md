# 0005 — Plano de execução

| Campo | Valor |
|---|---|
| Spec | [SPEC.md](SPEC.md) |
| Branch | `feat/0005-prompt-e-contexto` |
| Iniciado em | |
| Concluído em | |

## Baseline

| Verificação | Comando | Resultado | Data |
|---|---|---|---|
| Lint | `ruff check .` | | |
| Testes | `pytest -q` | | |
| Schema | `alembic check` | | |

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
- [ ] **Red**: `test_chat_sends_messages_in_order_and_format_only_when_requested`,
      `test_chat_empty_content_raises`.
- [ ] **Green**: implementação.
- [ ] **Commit**: `feat(ai): provider.chat com mensagens e format`

### T2 — `build_agent_messages`

- Critérios cobertos: CA-2, CA-3, CA-4
- Arquivos: `app/ai/context_builder.py` (nova função; remover
  `build_agent_context`, `build_playground_context`), `app/companies/profile.py`
  (`render_profile_text(profile, excluded)`), `tests/test_context_builder.py`.
- [ ] **Red**: `test_system_contains_agent_and_company_identity`,
      `test_system_omits_excluded_profile_fields_and_empty_profile`,
      `test_history_becomes_user_assistant_turns`,
      `test_truncation_emits_block_warning` (orçamento 6000, blocos grandes).
- [ ] **Green**: implementação com partilha 35/25/40.
- [ ] **Refactor**: `behavior_lines` da 0003 reutilizada.
- [ ] **Commit**: `feat(ai): prompt em system/history/user com ficha da empresa`

### T3 — `search_knowledge` unificado

- Critérios cobertos: CA-5, CA-10
- Arquivos: `app/ai/retrieval.py` (nova função; remover boosts
  institucionais; `rules` removido), `tests/test_vector_retrieval.py`,
  `tests/test_structured_knowledge.py`.
- [ ] **Red**: `test_search_knowledge_merges_documents_even_with_weak_faq`,
      `test_policy_wins_tie_against_faq`,
      `test_embedding_failure_degrades_to_lexical_with_warning`,
      `test_embedding_failure_without_lexical_raises`.
- [ ] **Green**: implementação.
- [ ] **Commit**: `feat(ai): busca unificada de conhecimento`

### T4 — Engine

- Critérios cobertos: CA-6, CA-7, CA-8
- Arquivos: `app/ai/engine.py`, `tests/test_ai_playground.py`.
- [ ] **Red**: `test_playground_rewrites_strong_faq_with_model`,
      `test_provider_down_with_strong_faq_answers_faq_literally`,
      `test_no_evidence_with_profile_calls_model_with_ficha`,
      `test_no_evidence_without_profile_offers_human_without_model`.
- [ ] **Green**: implementação; `_direct_faq_answer` vira
      `_faq_literal_fallback`, chamado só no `except` do provedor.
- [ ] **Commit**: `feat(ai): modelo sempre escreve; faq literal só em fallback`

### T5 — `leak_check`

- Critérios cobertos: CA-9
- Arquivos: `app/ai/validator.py`, `tests/test_ai_validator.py`.
- [ ] **Red**: `test_leak_check_replaces_answer_containing_never_promise`,
      `test_leak_check_ignores_short_items`.
- [ ] **Green**: implementação.
- [ ] **Commit**: `feat(ai): detecção de vazamento de instrução`

### T6 — Telemetria

- Critérios cobertos: CA-11
- Arquivos: `app/ai/models.py`, `app/ai/usage.py`, migration
  `<rev>_ai_usage_prompt_metrics.py`, `tests/test_ai_usage.py`.
- [ ] **Red**: `test_usage_records_prompt_characters_and_evidence_count`.
- [ ] **Green**: implementação.
- [ ] **Commit**: `feat(ai): métricas de prompt no uso`

### T7 — Pipeline persiste avisos novos

- Critérios cobertos: CA-4
- Arquivos: `app/conversations/pipeline.py`, `tests/test_conversation_pipeline.py`.
- [ ] **Red**: `test_pipeline_persists_context_truncated_warning`.
- [ ] **Green**: implementação.
- [ ] **Commit**: `feat(conversations): persiste avisos de contexto`

### T8 — Script de debug

- Critérios cobertos: CA-13
- Arquivos: `scripts/debug_agent_message.py`.
- [ ] Passo manual: `make local-debug-agent-message MESSAGE="vocês têm estacionamento?"` imprime fontes e blocos do system.
- [ ] **Commit**: `chore(scripts): debug imprime fontes e system`

### T9 — Frontend: avisos legíveis no Playground

- Critérios cobertos: CA-15
- Arquivos: `src/pages/AgentPlaygroundPage.tsx`,
  `src/test/specs/app/AgentPlaygroundPage.test.tsx`.
- [ ] **Red**: "traduz códigos de aviso conhecidos".
- [ ] **Green**: mapa de códigos → texto.
- [ ] **Commit**: `feat(frontend): avisos do playground legíveis`

### T10 — Documentação

- Critérios cobertos: CA-14
- Arquivos: `docs/features/CONVERSATION_FLOW.md`,
  `docs/features/KNOWLEDGE_ONBOARDING_AND_RAG.md`, `docs/ARCHITECTURE.md`,
  `docs/PRODUCT.md` (regra 14), `backend/.env.example`, `docs/STATE.md`,
  `docs/HISTORY.md`.
- [ ] **Commit**: `docs: prompt e contexto`

## Desvios do plano

## Verificação final

| Verificação | Comando | Resultado | Data |
|---|---|---|---|
| Lint | `ruff check .` | | |
| Testes | `pytest -q` | | |
| Schema | `alembic check` | | |
| Frontend | `npm run lint && npm test -- --run && npm run build` | | |

| Critério | Evidência | Resultado |
|---|---|---|
| CA-1 | `test_ai_provider.py` (2) | |
| CA-2 | `test_context_builder.py::test_system_*` | |
| CA-3 | `test_history_becomes_user_assistant_turns` | |
| CA-4 | `test_truncation_emits_block_warning`, `test_pipeline_persists_context_truncated_warning` | |
| CA-5 | `test_search_knowledge_merges_documents_even_with_weak_faq`, `test_policy_wins_tie_against_faq` | |
| CA-6 | `test_playground_rewrites_strong_faq_with_model` | |
| CA-7 | `test_provider_down_with_strong_faq_answers_faq_literally` | |
| CA-8 | `test_no_evidence_*` (2) | |
| CA-9 | `test_ai_validator.py` | |
| CA-10 | `test_embedding_failure_*` (2) | |
| CA-11 | `test_ai_usage.py` | |
| CA-12 | `grep` por símbolos removidos vazio; `ruff` | |
| CA-13 | passo manual T8 | |
| CA-14 | revisão manual (inclui `PRODUCT.md`) | |
| CA-15 | `AgentPlaygroundPage.test.tsx` | |

## Encerramento

- [ ] `docs/STATE.md`
- [ ] documento da funcionalidade
- [ ] `docs/API.md` (sem mudança de contrato; registrar avisos novos)
- [ ] `docs/backend/MAPA.md`
- [ ] `docs/ROADMAP.md` (K6 concluído)
- [ ] entrada em `docs/HISTORY.md`
- [ ] merge em `main` e branch apagada
- [ ] `docs/planning/QUADRO.md` atualizado
