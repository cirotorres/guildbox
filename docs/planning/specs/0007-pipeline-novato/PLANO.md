# 0007 — Plano de execução

| Campo | Valor |
|---|---|
| Spec | [SPEC.md](SPEC.md) |
| Branch | `feat/0007-pipeline-novato` |
| Iniciado em | |
| Concluído em | |

## Baseline

| Verificação | Comando | Resultado | Data |
|---|---|---|---|
| Lint | `ruff check .` | | |
| Testes | `pytest -q` | | |
| Schema | `alembic check` | | |
| Frontend | `npm run lint && npm test -- --run && npm run build` | | |

## Ordem

```text
T1 readiness (service+rota) ─ T2 base principal via API
T3 schema/status de indexação ─ T4 job + request_reindex ─ T5 endpoint 202
T6 Home ─ T7 Agent (vazio real + confirmação) ─ T8 Conhecimento/Base ─ T9 docs
```

Convenção dos passos **Red**: quando a tarefa não indicar outro comando, o
comando é `pytest -q <arquivo_de_teste>` (backend) ou
`npm test -- --run <arquivo>` (frontend) e a falha esperada é
`ImportError`/`AttributeError`/404 para símbolo ou rota ainda inexistente ou
`AssertionError` quando o comportamento muda. Tarefas sem linha **Refactor**
não preveem refatoração.

Decisão a registrar em T4 (TECNICO.md): `request_reindex` só acumula ids em
`db.info["reindex_base_ids"]`; o envio acontece uma vez por requisição em
`get_db` após o `yield` (SPEC §2). Motivo: uma publicação de onboarding faz
vários commits e deve gerar um único job; testes inspecionam `db.info` e
substituem `send`.

## Tarefas

### T1 — Prontidão

- Critérios cobertos: CA-1, CA-2, CA-3, CA-4
- Arquivos: `app/companies/readiness.py` (novo), `app/companies/schemas.py`
  (`ReadinessOut`, `ReadinessStep`), `app/companies/router.py`
  (`GET /companies/me/readiness`), `tests/test_company_readiness.py`.
- [ ] **Red**: `test_new_company_is_incomplete_with_channel_as_next_step`,
      `test_complete_scenario_scores_100`,
      `test_attention_states` (3 cenários),
      `test_operator_reads_and_tenant_isolation`.
- [ ] **Green**: implementação.
- [ ] **Refactor**: pesos e faixas em constantes nomeadas.
- [ ] **Commit**: `feat(companies): prontidão da operação`

### T2 — Base principal via API

- Critérios cobertos: CA-10
- Arquivos: `app/knowledge/router.py` (`POST /knowledge/bases/primary`),
  `tests/test_knowledge_bases.py`.
- [ ] **Red**: `test_post_primary_is_idempotent_and_owner_only`.
- [ ] **Green**: chama `ensure_primary_base`.
- [ ] **Commit**: `feat(knowledge): endpoint da base principal`

### T3 — Status de indexação e coluna de erro

- Critérios cobertos: base para CA-5..CA-8
- Arquivos: `app/knowledge/models.py` (`QUEUED`, `INDEXING`,
  `structured_index_error`), migration `<rev>_structured_index_error.py`,
  `app/core/config.py` (`structured_index_auto_enabled`), `.env.example`,
  `tests/conftest.py` (`STRUCTURED_INDEX_AUTO_ENABLED=false`).
- [ ] **Red**: `tests/test_schema_0007.py::test_index_error_column_exists`.
- [ ] **Green**: implementação.
- [ ] **Commit**: `feat(schema): estados de indexação e erro`

### T4 — Job de reindexação e `request_reindex`

- Critérios cobertos: CA-5, CA-6, CA-7, CA-9
- Arquivos: `app/knowledge/structured_indexing.py`
  (`request_reindex`, `index_structured_knowledge_base_by_id`, `enqueue_pending_reindex`),
  `app/knowledge/service.py` (`_bump_content_version(db, base)`),
  `app/core/database.py` (`get_db` chama `enqueue_pending_reindex` após o
  `yield` quando não houve exceção), `app/companies/profile.py`
  (`update_profile` pede reindex da principal), `app/workers/tasks.py`
  (actor), `tests/test_structured_index_job.py`.
- [ ] **Red**: `test_faq_create_queues_base_and_sends_one_job` (`send`
      monkeypatched), `test_publish_run_with_five_items_sends_one_job`,
      `test_failed_request_sends_nothing`,
      `test_job_indexes_queued_base_and_sets_version`,
      `test_job_skips_when_already_indexed`,
      `test_job_requeues_when_version_advanced_during_indexing`,
      `test_job_marks_failed_with_error`,
      `test_profile_update_requests_primary_reindex_only_on_change`.
- [ ] **Green**: implementação.
- [ ] **Refactor**: reutilizar `_drafts_for_base` e o loop de lotes atual.
- [ ] **Commit**: `feat(knowledge): reindexação automática por job`

### T5 — Endpoint assíncrono

- Critérios cobertos: CA-8
- Arquivos: `app/knowledge/router.py`, `app/knowledge/service.py`,
  `tests/test_structured_knowledge.py`.
- [ ] **Red**: `test_structured_index_endpoint_returns_202_when_auto_enabled`,
      `test_structured_index_endpoint_runs_sync_when_auto_disabled`.
- [ ] **Green**: implementação.
- [ ] **Commit**: `feat(knowledge): reindexação enfileirada pela API`

### T6 — Home com primeiros passos

- Critérios cobertos: CA-11
- Arquivos: `src/api/companies.ts` (`readiness`), `src/api/dashboard.ts`,
  `src/api/types.ts`, `src/pages/DashboardPage.tsx`,
  `src/features/readiness/ReadinessChecklist.tsx`,
  `src/test/specs/app/DashboardPage.test.tsx`.
- [ ] **Red**: "renderiza primeiros passos com o próximo destacado",
      "não contém rótulos F3/F4/F5".
- [ ] **Green**: implementação.
- [ ] **Commit**: `feat(frontend): primeiros passos na home`

### T7 — Agent: vazio real e confirmação de ativação

- Critérios cobertos: CA-12
- Arquivos: `src/pages/AgentDetailPage.tsx`, `src/pages/NewAgentPage.tsx`,
  `src/api/knowledge.ts` (`createPrimaryBase`),
  `src/test/specs/app/AgentDetailPage.test.tsx`.
- [ ] **Red**: "pede confirmação antes de ativar quando level=testable",
      "cria base principal a partir do estado vazio".
- [ ] **Green**: implementação.
- [ ] **Commit**: `feat(frontend): ativação consciente e base principal no agent`

### T8 — Conhecimento e Base

- Critérios cobertos: CA-13 (parte visual)
- Arquivos: `src/pages/KnowledgeBasesPage.tsx`, `src/pages/KnowledgeBasePage.tsx`.
- [ ] **Red**: "mostra indicador discreto em queued/indexing e erro em
      failed".
- [ ] **Green**: implementação; botão migra para avançado.
- [ ] **Commit**: `feat(frontend): indicador de indexação e selo de base principal`

### T9 — Documentação

- Critérios cobertos: CA-14
- Arquivos: `docs/API.md`, `docs/backend/MAPA.md`, `docs/backend/TECNICO.md`
  (decisão de enfileiramento), `docs/features/KNOWLEDGE.md`,
  `docs/PRODUCT.md` (ativação não bloqueia), `.env.example`, `docs/STATE.md`,
  `docs/HISTORY.md`.
- [ ] **Commit**: `docs: pipeline do novato`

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
| CA-1..CA-4 | `test_company_readiness.py` | |
| CA-5 | `test_faq_create_queues_base_and_sends_one_job`, `test_publish_run_with_five_items_sends_one_job`, `test_failed_request_sends_nothing` | |
| CA-6 | `test_job_*` (3) | |
| CA-7 | `test_job_marks_failed_with_error` | |
| CA-8 | `test_structured_index_endpoint_*` (2) | |
| CA-9 | `test_profile_update_requests_primary_reindex_only_on_change` | |
| CA-10 | `test_post_primary_is_idempotent_and_owner_only` | |
| CA-11 | `DashboardPage.test.tsx` | |
| CA-12 | `AgentDetailPage.test.tsx` | |
| CA-13 | comandos verdes | |
| CA-14 | revisão manual | |

## Encerramento

- [ ] `docs/STATE.md`
- [ ] documento da funcionalidade
- [ ] `docs/API.md`
- [ ] `docs/backend/MAPA.md`
- [ ] `docs/ROADMAP.md` (K4 item 9)
- [ ] entrada em `docs/HISTORY.md`
- [ ] merge em `main` e branch apagada
- [ ] `docs/planning/QUADRO.md` atualizado
