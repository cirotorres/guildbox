# 0006 — Plano de execução

| Campo | Valor |
|---|---|
| Spec | [SPEC.md](SPEC.md) |
| Branch | `feat/0006-catalogo-consulta` |
| Iniciado em | 2026-10-27 |
| Concluído em | 2026-10-27 (verde na branch de refatoração, sem merge) |

## Baseline

| Verificação | Comando | Resultado | Data |
|---|---|---|---|
| Lint | `ruff check .` | All checks passed! | 2026-10-27 |
| Testes | `pytest -q` | 531 passed (fim da 0005, `8b8d829`) | 2026-10-27 |
| Schema | `alembic check` | limpo em `c5d1e2f3a4b5` | 2026-10-27 |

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
- [x] **Red**: `tests/test_schema_0006.py::test_pg_trgm_and_indexes_exist`.
- [x] **Green**: `CREATE EXTENSION IF NOT EXISTS pg_trgm`; índices GIN.
- [x] **Commit**: `feat(schema): trigram no catálogo`

### T2 — `catalog_lookup.lookup`

- Critérios cobertos: CA-1, CA-2, CA-3
- Arquivos: `app/knowledge/catalog_lookup.py`, `tests/test_catalog_lookup.py`
  (fixture com barbearia: 4 serviços, 2 produtos, categorias "Corte",
  "Barba", "Produtos").
- [x] **Red**: `test_lookup_matches_by_name_and_typo_and_cuts_unrelated`,
      `test_lookup_sort_price_asc_excludes_on_request`,
      `test_lookup_filters_kind_category_and_price_range`,
      `test_lookup_limit_none_returns_all`,
      `test_lookup_is_isolated_by_agent_base_status_and_tenant`.
- [x] **Green**: SQL com `similarity` + filtros + ordenação.
- [x] **Refactor**: `format_price(mode, amount, currency)` em
      `app/knowledge/pricing.py` com teste pt-BR.
- [x] **Commit**: `feat(knowledge): consulta estruturada de catálogo`

### T3 — Interpretação determinística da pergunta

- Critérios cobertos: CA-4
- Arquivos: `app/knowledge/catalog_lookup.py::query_from_message`,
  `tests/test_catalog_lookup.py`.
- [x] **Red**: `test_query_from_message_cases` (parametrizado com ≥ 8
      frases, incluindo `None` para endereço/horário).
- [x] **Green**: implementação.
- [x] **Commit**: `feat(knowledge): interpretação de perguntas de catálogo`

### T4 — Índice semântico sem campos operacionais

- Critérios cobertos: CA-5
- Arquivos: `app/knowledge/structured_indexing.py`, `app/ai/retrieval.py`
  (excerpt lexical; remover `_price` dos dois módulos),
  `tests/test_structured_knowledge.py`.
- [x] **Red**: `test_catalog_drafts_exclude_operational_fields`,
      `test_lexical_catalog_excerpt_excludes_operational_fields`.
- [x] **Green**: implementação.
- [x] **Commit**: `feat(knowledge): índice de catálogo só com texto descritivo`

### T5 — Engine com bloco de catálogo e fallback tipado

- Critérios cobertos: CA-6, CA-7, CA-11
- Arquivos: `app/ai/engine.py`, `app/ai/context_builder.py` (bloco),
  `app/ai/retrieval.py` (remover `_price_catalog_boost`,
  `looks_like_price_query`), `tests/test_ai_playground.py`.
- [x] **Red**: `test_price_question_sends_catalog_block_and_dedupes_sources`,
      `test_provider_down_price_fallback_uses_lookup_items_ptbr`.
- [x] **Green**: implementação; remover `_catalog_price_line`, `_excerpt_field`.
- [x] **Commit**: `feat(ai): catálogo consultado no prompt e no fallback`

### T6 — V2 usa `lookup`

- Critérios cobertos: CA-8
- Arquivos: `app/agent_runtime/scheduling.py::_available_services`,
  remover `_format_service_price`; `tests/test_scheduling_agent_v2_runtime.py`.
- [x] **Red**: teste existente de serviços disponíveis adaptado para
      verificar uso de `format_price`.
- [x] **Green**: implementação.
- [x] **Commit**: `refactor(scheduling): catálogo da V2 via lookup`

### T7 — Endpoint técnico

- Critérios cobertos: CA-9
- Arquivos: `app/ai/router.py`, `app/ai/schemas.py`
  (`CatalogLookupRequest/ItemOut`), `tests/test_ai_playground.py`.
- [x] **Red**: `test_catalog_lookup_endpoint_validates_and_isolates`.
- [x] **Green**: implementação.
- [x] **Commit**: `feat(ai): endpoint técnico de consulta de catálogo`

### T8 — Debug e docs

- Critérios cobertos: CA-12
- Arquivos: `scripts/debug_agent_message.py`, `docs/features/KNOWLEDGE.md`,
  `docs/features/CONVERSATION_FLOW.md`, `docs/API.md`, `docs/backend/MAPA.md`,
  `docs/STATE.md`, `docs/HISTORY.md`.
- [x] **Commit**: `docs: catálogo como consulta`

## Desvios do plano

- **E3 do guia mestre:** a 0005 já estava concluída nesta linha; a T5
  implementou só o bloco "CATÁLOGO CONSULTADO" (nenhuma variante
  `PlaygroundSource`).
- **T4 + T5 num commit (`af0a30f`):** tirar o preço do excerpt sem o bloco de
  catálogo deixaria três testes de preço vermelhos.
- **`query_from_message(message, *, catalog_terms=())`:** os nomes/categorias
  do catálogo entram por parâmetro (`catalog_terms(db, company, agent)`), já
  que a assinatura da SPEC não recebe a Company. O texto mantém os acentos
  da mensagem (trigram/ILIKE contra "Corte clássico").
- **Renderização do índice:** linhas vazias (categoria/descrição ausentes)
  são omitidas; "Exige agendamento" também saiu (é campo operacional e o
  exemplo da SPEC não o lista).
- **Instrução do system:** "Para preço, duração e disponibilidade use somente
  o CATÁLOGO CONSULTADO do turno; sem ele, não informe valores nem
  disponibilidade" substitui a regra antiga de priorizar itens de catálogo.
- **Fallback sem provedor:** deixa de depender de `looks_like_price_query`
  (removida pela CA-11); entra quando a consulta de catálogo devolveu itens
  e a melhor fonte não é uma FAQ forte. Até 3 itens.
- **T6 / CA-8 x §5:** a §5 cita `only_available=True`, mas a consulta antiga
  aceitava serviços com disponibilidade `on_request` (só excluía
  `unavailable`) e exigia duração. Para cumprir a CA-8 ("mesmo conjunto de
  antes"), `_available_services` usa `lookup(kind="service", limit=None)` e
  aplica os filtros antigos (agendável, com duração, não indisponível) e a
  deduplicação por nome (consulta ao banco só quando há nomes repetidos).
  O `lookup` acrescenta o filtro de Base ativa, que a consulta antiga não
  tinha. Os 13 testes unitários da V2 que simulavam
  `list_schedulable_services_for_agent` passam a simular o `lookup`
  (`_stub_catalog`); o teste de banco ficou em
  `tests/test_scheduling_agent_v2_catalog.py` (o arquivo da V2 é `no_db`).
- **Arquivamento de Base associada:** a API proíbe (409); o teste de
  isolamento simula a Base arquivada por `UPDATE` direto (defesa extra do
  filtro).
- **Fixtures:** "Combo corte e barba" ficou na categoria "Corte" para a
  ordem decrescente da CA-1 ser real (na categoria "Barba" os dois itens
  empatam pela própria fórmula).
- **T8:** passo manual pelo script local (mesmo motivo da 0005/T8).
- **`pg_trgm`:** disponível (1.6) no PostgreSQL da suíte e do dev; a
  migration usa `CREATE EXTENSION IF NOT EXISTS`; o downgrade remove só os
  índices.

## Verificação final

| Verificação | Comando | Resultado | Data |
|---|---|---|---|
| Lint | `ruff check .` | All checks passed! | 2026-10-27 |
| Testes | `pytest -q` | 561 passed, 0 failed (424,6 s) | 2026-10-27 |
| Schema | `alembic check` | limpo em `d7e8f9a0b1c2`; upgrade/downgrade/upgrade ensaiado nos dois bancos | 2026-10-27 |
| Frontend | `npm test -- --run` | 78 passed (sem mudança no frontend) | 2026-10-27 |

| Critério | Evidência | Resultado |
|---|---|---|
| CA-1 | `test_lookup_matches_by_name_and_typo_and_cuts_unrelated` | verde |
| CA-2 | `test_lookup_sort_price_asc_excludes_on_request`, `test_lookup_filters_*` | verde |
| CA-3 | `test_lookup_is_isolated_*` | verde |
| CA-4 | `test_query_from_message_cases` | verde (13 frases + catálogo + acentos) |
| CA-5 | `test_catalog_drafts_exclude_operational_fields`, `test_lexical_catalog_excerpt_excludes_operational_fields` | verde |
| CA-6 | `test_price_question_sends_catalog_block_and_dedupes_sources` | verde |
| CA-7 | `test_provider_down_price_fallback_uses_lookup_items_ptbr` | verde (fixed, starting_at, on_request) |
| CA-8 | teste V2 adaptado + `test_lookup_limit_none_returns_all` | verde (`test_scheduling_agent_v2_catalog.py`, 26 serviços) |
| CA-9 | `test_catalog_lookup_endpoint_validates_and_isolates` | verde |
| CA-10 | `test_schema_0006.py` + `alembic check` | verde |
| CA-11 | `grep` vazio + `ruff` | `grep` vazio em `app/` e `scripts/`; ruff limpo |
| CA-12 | revisão manual | `KNOWLEDGE.md`, `CONVERSATION_FLOW.md`, `API.md` §10, `MAPA.md`, `STATE.md`, `HISTORY.md` |

## Encerramento

- [x] `docs/STATE.md`
- [x] documento da funcionalidade
- [x] `docs/API.md`
- [x] `docs/backend/MAPA.md`
- [x] `docs/ROADMAP.md` (sem item próprio; K6 já registrado na 0005)
- [x] entrada em `docs/HISTORY.md`
- [ ] merge em `main` e branch apagada (fora desta operação: NO MERGE)
- [x] `docs/planning/QUADRO.md` atualizado
