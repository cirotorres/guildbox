# 0007 — Plano de execução

| Campo | Valor |
|---|---|
| Spec | [SPEC.md](SPEC.md) |
| Branch | `feat/0007-pipeline-novato` (executada em `feat/refactor-0002-0009`, ver guia mestre) |
| Iniciado em | 2026-10-27 |
| Concluído em | 2026-10-27 (verde na branch de refatoração; sem merge) |

## Baseline

| Verificação | Comando | Resultado | Data |
|---|---|---|---|
| Lint | `ruff check .` | All checks passed! | 2026-10-27 |
| Testes | `pytest -q` | 479 passed (HEAD verde da 0004, `ceb758d`) | 2026-10-27 |
| Schema | `alembic check` | sem diferenças; head `298487d00b28` | 2026-10-27 |
| Frontend | `npm run lint && npm test -- --run && npm run build` | lint 0 erros (2 avisos pré-existentes); 68 passed; build ok | 2026-10-27 |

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

### Ordem: T3 antes de T1

`test_company_readiness.py` cobre Base `failed` com `structured_index_error`,
coluna criada na T3. A T3 (schema) foi feita antes da T1 para o RED da T1
falhar só pela ausência da rota. Incidente: o arquivo de teste da T1 (ainda
RED) entrou por engano no primeiro commit da T3 (`1c75fa0`, descartado). O
commit era local e não compartilhado; foi refeito sem o arquivo antes de
seguir (`cbac4ea`). A partir daí, as cadeias de commit usam `pipefail`.

### T4 + emenda E4 — reindexação automática e recuperação de órfãos

Decisões de implementação:

- **Perfil incrementa a versão da Base principal.** O job é debounced pela
  versão; sem isso, um pedido vindo do Perfil seria descartado como "já
  indexado". `update_profile`/`merge_profile` com mudança efetiva chamam
  `bump_index_version` na principal ativa.
- O job lê as fontes **sem** `FOR UPDATE` (`_drafts_for_base(lock=False)`),
  para o embedding não travar edições concorrentes. A versão gravada é a do
  início; se avançou, a Base volta a `queued` e um novo job é enviado.
- Envio ao broker centralizado em `dispatch_reindex`; falha vira log e a Base
  fica `queued` com `structured_index_requested_at`.
- `get_db` envia os pedidos acumulados em `db.info["reindex_base_ids"]` só
  quando a requisição termina sem exceção.

**Recuperação (E4).** Colunas `structured_index_requested_at` (ao entrar em
`queued`) e `structured_index_started_at` (ao entrar em `indexing`);
`reconcile_structured_indexes(db, company_id=None, now=None, limit=50)` é
limitada (`LIMIT` + `FOR UPDATE SKIP LOCKED`) e idempotente: reenvia `queued`
mais velha que `STRUCTURED_INDEX_QUEUED_GRACE_SECONDS` (120 s) e devolve a
`queued` (reenviando) `indexing` mais velha que
`STRUCTURED_INDEX_INDEXING_STALE_SECONDS` (900 s, acima do `time_limit` de
600 s do actor). Com a flag desligada, órfãos voltam a `pending`.

Gatilhos determinísticos (o repositório não tem agendador):

1. boot do worker — middleware `StructuredIndexRecovery.after_worker_boot`
   envia uma varredura global (`reconcile_structured_indexes` actor);
2. fim de cada job `index_structured_knowledge_base` — varredura global
   limitada;
3. leitura (`read-repair` por Company) — `GET /knowledge/bases`,
   `GET /knowledge/bases/{id}` e `GET /companies/me/readiness`, ou seja,
   exatamente onde a UI mostra "Atualizando conhecimento…";
4. o actor `reconcile_structured_indexes` também pode ser enviado por cron
   externo (como `drain_conversation_outbox`).

Cenários cobertos por teste: envio perdido (broker fora do ar → requisição
201, Base `queued`); falha entre persistir e enfileirar (requisição que
comita e depois levanta exceção não envia nada, e o reconciliador encontra a
Base); `indexing` parada; carência e idempotência; limite e escopo por
Company; varredura no fim do job; boot do worker.

### T5 — pedido manual força reconstrução

Com a reindexação automática, `POST .../structured-index` zera
`structured_index_version` antes de enfileirar; sem isso o debounce do job
descartaria um "Reindexar agora"/"Tentar novamente" com a versão em dia.

### T6–T8 — frontend

- A Home perdeu o link "Contar sobre a empresa" que a 0004 pôs no
  cabeçalho: o checklist já aponta esse passo. Em Conhecimento, o cartão do
  Perfil substitui o link do cabeçalho.
- Na Base, além dos estados da SPEC, `pending` (modo manual) e versão
  defasada mantêm o alerta com "Reindexar agora"; "Configurações avançadas"
  sempre oferece a reconstrução para o Owner.
- A aba Onboarding (cartão, só na principal) ficou por último, depois de
  Documentos.
- Confirmação de ativação: se a prontidão não carregar, a ativação segue
  (o checklist só orienta).

## Verificação final

| Verificação | Comando | Resultado | Data |
|---|---|---|---|
| Lint | `ruff check .` | All checks passed! | 2026-10-27 |
| Testes | `pytest -q` | 506 passed, 0 failed | 2026-10-27 |
| Schema | `alembic check` | No new upgrade operations detected; head `ba8b08f2edcc` | 2026-10-27 |
| Frontend | `npm run lint && npm test -- --run && npm run build` | lint 0 erros (2 avisos pré-existentes); 77 passed; build ok | 2026-10-27 |

| Critério | Evidência | Resultado |
|---|---|---|
| CA-1..CA-4 | `test_company_readiness.py` (6) | ✅ |
| CA-5 | `test_faq_create_queues_base_and_sends_one_job`, `test_publish_run_with_five_items_sends_one_job`, `test_failed_request_sends_nothing_and_stays_recoverable` | ✅ |
| CA-6 | `test_job_indexes_queued_base_and_sets_version`, `test_job_skips_when_already_indexed`, `test_job_requeues_when_version_advanced_during_indexing` | ✅ |
| CA-7 | `test_job_marks_failed_with_error` | ✅ |
| CA-8 | `test_structured_index_endpoint_returns_202_when_auto_enabled`, `..._runs_sync_when_auto_disabled` | ✅ |
| CA-9 | `test_profile_update_requests_primary_reindex_only_on_change` | ✅ |
| CA-10 | `test_post_primary_is_idempotent_and_owner_only` | ✅ |
| CA-11 | `DashboardPage.test.tsx` (3) | ✅ |
| CA-12 | `AgentDetailPage.test.tsx` (3) | ✅ |
| CA-13 | comandos verdes acima | ✅ |
| CA-14 | `API.md`, `MAPA.md`, `TECNICO.md` (enfileiramento e recuperação E4), `KNOWLEDGE.md`, `PRODUCT.md` (regra 35), `.env.example`, `STATE.md`, `HISTORY.md`, `QUADRO.md` | ✅ |
| E4 | `test_reconcile_*` (3), `test_reading_bases_repairs_orphans_of_the_company`, `test_job_end_sweeps_other_orphans`, `test_worker_boot_triggers_recovery_sweep`, `test_broker_failure_does_not_break_request`, `test_failed_request_sends_nothing_and_stays_recoverable` | ✅ |

## Encerramento

- [x] `docs/STATE.md`
- [x] documento da funcionalidade (`features/KNOWLEDGE.md`)
- [x] `docs/API.md`
- [x] `docs/backend/MAPA.md` (e `TECNICO.md`)
- [x] `docs/ROADMAP.md` (K4 item 9 já concluído na 0004; nada novo)
- [x] entrada em `docs/HISTORY.md`
- [ ] merge em `main` e branch apagada — **não se aplica neste ciclo** (guia mestre: NO MERGE)
- [x] `docs/planning/QUADRO.md` atualizado
