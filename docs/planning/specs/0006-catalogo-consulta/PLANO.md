# 0006 — Plano de execução

| Campo | Valor |
|---|---|
| Spec | [SPEC.md](SPEC.md) |
| Branch | `feat/0006-catalogo-consulta` |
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
`ImportError`/`AttributeError`/404 para símbolo ou rota ainda inexistente ou
`AssertionError` quando o comportamento muda. Tarefas sem linha **Refactor**
não preveem refatoração.

## Ordem

```text
T1 migration pg_trgm ─ T2 lookup ─ T3 query_from_message ─ T4 índice sem preço ─ T5 engine + fallback ─ T6 V2 usa lookup ─ T7 endpoint técnico ─ T8 debug/docs
```

Se 0005 já estiver em `main`, T5 implementa o bloco "CATÁLOGO CONSULTADO";
caso contrário, implementa a variante `PlaygroundSource` e registra em
"Desvios".

## Tarefas

### T1 — Extensão e índices

- Critérios cobertos: CA-10
- Arquivos: migration `<rev>_catalog_trigram.py`.
- [ ] **Red**: `tests/test_schema_0006.py::test_pg_trgm_and_indexes_exist`.
- [ ] **Green**: `CREATE EXTENSION IF NOT EXISTS pg_trgm`; índices GIN.
- [ ] **Commit**: `feat(schema): trigram no catálogo`

### T2 — `catalog_lookup.lookup`

- Critérios cobertos: CA-1, CA-2, CA-3
- Arquivos: `app/knowledge/catalog_lookup.py`, `tests/test_catalog_lookup.py`
  (fixture com barbearia: 4 serviços, 2 produtos, categorias "Corte",
  "Barba", "Produtos").
- [ ] **Red**: `test_lookup_matches_by_name_and_typo_and_cuts_unrelated`,
      `test_lookup_sort_price_asc_excludes_on_request`,
      `test_lookup_filters_kind_category_and_price_range`,
      `test_lookup_limit_none_returns_all`,
      `test_lookup_is_isolated_by_agent_base_status_and_tenant`.
- [ ] **Green**: SQL com `similarity` + filtros + ordenação.
- [ ] **Refactor**: `format_price(mode, amount, currency)` em
      `app/knowledge/pricing.py` com teste pt-BR.
- [ ] **Commit**: `feat(knowledge): consulta estruturada de catálogo`

### T3 — Interpretação determinística da pergunta

- Critérios cobertos: CA-4
- Arquivos: `app/knowledge/catalog_lookup.py::query_from_message`,
  `tests/test_catalog_lookup.py`.
- [ ] **Red**: `test_query_from_message_cases` (parametrizado com ≥ 8
      frases, incluindo `None` para endereço/horário).
- [ ] **Green**: implementação.
- [ ] **Commit**: `feat(knowledge): interpretação de perguntas de catálogo`

### T4 — Índice semântico sem campos operacionais

- Critérios cobertos: CA-5
- Arquivos: `app/knowledge/structured_indexing.py`, `app/ai/retrieval.py`
  (excerpt lexical; remover `_price` dos dois módulos),
  `tests/test_structured_knowledge.py`.
- [ ] **Red**: `test_catalog_drafts_exclude_operational_fields`,
      `test_lexical_catalog_excerpt_excludes_operational_fields`.
- [ ] **Green**: implementação.
- [ ] **Commit**: `feat(knowledge): índice de catálogo só com texto descritivo`

### T5 — Engine com bloco de catálogo e fallback tipado

- Critérios cobertos: CA-6, CA-7, CA-11
- Arquivos: `app/ai/engine.py`, `app/ai/context_builder.py` (bloco),
  `app/ai/retrieval.py` (remover `_price_catalog_boost`,
  `looks_like_price_query`), `tests/test_ai_playground.py`.
- [ ] **Red**: `test_price_question_sends_catalog_block_and_dedupes_sources`,
      `test_provider_down_price_fallback_uses_lookup_items_ptbr`.
- [ ] **Green**: implementação; remover `_catalog_price_line`, `_excerpt_field`.
- [ ] **Commit**: `feat(ai): catálogo consultado no prompt e no fallback`

### T6 — V2 usa `lookup`

- Critérios cobertos: CA-8
- Arquivos: `app/agent_runtime/scheduling.py::_available_services`,
  remover `_format_service_price`; `tests/test_scheduling_agent_v2_runtime.py`.
- [ ] **Red**: teste existente de serviços disponíveis adaptado para
      verificar uso de `format_price`.
- [ ] **Green**: implementação.
- [ ] **Commit**: `refactor(scheduling): catálogo da V2 via lookup`

### T7 — Endpoint técnico

- Critérios cobertos: CA-9
- Arquivos: `app/ai/router.py`, `app/ai/schemas.py`
  (`CatalogLookupRequest/ItemOut`), `tests/test_ai_playground.py`.
- [ ] **Red**: `test_catalog_lookup_endpoint_validates_and_isolates`.
- [ ] **Green**: implementação.
- [ ] **Commit**: `feat(ai): endpoint técnico de consulta de catálogo`

### T8 — Debug e docs

- Critérios cobertos: CA-12
- Arquivos: `scripts/debug_agent_message.py`, `docs/features/KNOWLEDGE.md`,
  `docs/features/CONVERSATION_FLOW.md`, `docs/API.md`, `docs/backend/MAPA.md`,
  `docs/STATE.md`, `docs/HISTORY.md`.
- [ ] **Commit**: `docs: catálogo como consulta`

## Desvios do plano

## Verificação final

| Verificação | Comando | Resultado | Data |
|---|---|---|---|
| Lint | `ruff check .` | | |
| Testes | `pytest -q` | | |
| Schema | `alembic check` | | |

| Critério | Evidência | Resultado |
|---|---|---|
| CA-1 | `test_lookup_matches_by_name_and_typo_and_cuts_unrelated` | |
| CA-2 | `test_lookup_sort_price_asc_excludes_on_request`, `test_lookup_filters_*` | |
| CA-3 | `test_lookup_is_isolated_*` | |
| CA-4 | `test_query_from_message_cases` | |
| CA-5 | `test_catalog_drafts_exclude_operational_fields`, `test_lexical_catalog_excerpt_excludes_operational_fields` | |
| CA-6 | `test_price_question_sends_catalog_block_and_dedupes_sources` | |
| CA-7 | `test_provider_down_price_fallback_uses_lookup_items_ptbr` | |
| CA-8 | teste V2 adaptado + `test_lookup_limit_none_returns_all` | |
| CA-9 | `test_catalog_lookup_endpoint_validates_and_isolates` | |
| CA-10 | `test_schema_0006.py` + `alembic check` | |
| CA-11 | `grep` vazio + `ruff` | |
| CA-12 | revisão manual | |

## Encerramento

- [ ] `docs/STATE.md`
- [ ] documento da funcionalidade
- [ ] `docs/API.md`
- [ ] `docs/backend/MAPA.md`
- [ ] `docs/ROADMAP.md`
- [ ] entrada em `docs/HISTORY.md`
- [ ] merge em `main` e branch apagada
- [ ] `docs/planning/QUADRO.md` atualizado
