# 0003 — Plano de execução

| Campo | Valor |
|---|---|
| Spec | [SPEC.md](SPEC.md) |
| Branch | `feat/0003-perfil-empresa-destinos` (executada em `feat/refactor-0002-0009`, ver guia mestre) |
| Iniciado em | 2026-10-27 |
| Concluído em | 2026-10-27 (verde na branch de refatoração; sem merge) |

## Baseline

Executada no HEAD verde da 0002 (`f456180`) na branch de refatoração.

| Verificação | Comando | Resultado | Data |
|---|---|---|---|
| Lint | `ruff check .` | All checks passed! | 2026-10-27 |
| Testes | `pytest -q` | 380 passed (`.env` do exemplo e de desenvolvimento) | 2026-10-27 |
| Schema | `alembic check` | sem diferenças; head `b6a4f8d2c913` | 2026-10-27 |

Comandos sempre a partir de `backend/` com `./.venv/bin/...`; frontend a
partir de `frontend/`.

Convenção dos passos **Red** deste plano: quando a tarefa não indicar outro
comando, o comando é `pytest -q <arquivo_de_teste>` e a falha esperada é
`ImportError`/`AttributeError` para símbolo ou rota ainda inexistente
(404 em rota nova) ou `AssertionError` quando o comportamento muda. Tarefas
sem linha **Refactor** não preveem refatoração.

## Ordem e dependências entre tarefas

```text
T1 modelo+migration (schema) ─┬─ T2 Perfil (service+API)
                              ├─ T3 Políticas (service+API, remoção de /rules)
                              ├─ T4 Base principal
                              └─ T5 campos do Agent
T6 template v2 ─ T7 preview ─ T8 publish ─ T9 migração de dados
T10 indexação/retrieval/context ─ T11 seeds e scripts
T12 frontend ─ T13 docs
```

T2–T5 são independentes entre si após T1. T9 depende de T2–T5 e T8.

## Tarefas

### T1 — Schema: tabelas e colunas novas (sem migração de dados)

- Critérios cobertos: base para CA-1..CA-7, CA-12
- Arquivos: `app/companies/models.py` (`CompanyProfile`),
  `app/knowledge/models.py` (`KnowledgeKind.POLICY`, `CustomerPolicy`,
  `KnowledgeBase.is_primary`, `StructuredKnowledgeEmbedding.id`/`knowledge_id`
  nullable, enums de publicação), `app/agents/models.py` (7 colunas),
  `migrations/versions/<rev>_company_profile_policies_agent_behavior.py`
  (nesta tarefa só a DDL **aditiva**: criar tabelas/colunas/índices e o
  enum `StructuredSourceKind`; o `DROP TABLE company_rules`, a reescrita de
  `target_kind`/`action` e toda a parte de dados entram em T9 na **mesma**
  migration, por isso T1 deixa `_migrate_data()` vazia e marcada `# T9`),
  `migrations/env.py` (import dos models), `pyproject.toml` (marcador
  `migration` registrado em `[tool.pytest.ini_options] markers`).
- [ ] **Red**: `tests/test_schema_0003.py::test_tables_and_columns_exist`
      consulta `information_schema` após `alembic upgrade head` e espera
      `company_profiles`, `customer_policies`, `agents.emoji_usage`,
      `knowledge_bases.is_primary`, `structured_knowledge_embeddings.id`.
      Comando: `pytest -q tests/test_schema_0003.py`. Falha esperada:
      tabelas ausentes.
- [ ] **Green**: models + migration; `alembic upgrade head` no banco de
      teste (o conftest exige head aplicado).
- [ ] **Refactor**: `alembic check` sem diferenças.
- [ ] **Commit**: `feat(schema): perfil da empresa, políticas e comportamento do agent`

### T2 — Perfil da Empresa: service, completude e rotas

- Critérios cobertos: CA-1, CA-2, CA-3
- Arquivos: `app/companies/profile.py` (novo: `PROFILE_FIELDS`,
  `get_or_create_profile`, `update_profile`, `profile_completion`,
  `render_profile_text`), `app/companies/schemas.py`
  (`CompanyProfileUpdate`, `CompanyProfileOut`), `app/companies/router.py`
  (`GET/PUT /companies/me/profile`), `tests/test_company_profile.py`.
- [ ] **Red**: `test_profile_is_created_empty_on_first_read`,
      `test_owner_updates_profile_and_bumps_version_once`,
      `test_operator_cannot_update_profile`,
      `test_profile_is_tenant_isolated`,
      `test_profile_completion_weights` (parametrizado com a tabela de pesos
      da SPEC §1). Comando: `pytest -q tests/test_company_profile.py`.
      Falha esperada: 404 nas rotas / ImportError.
- [ ] **Green**: implementação mínima.
- [ ] **Refactor**: `render_profile_text` com teste de snapshot curto
      (`test_render_profile_text_lists_only_filled_fields`).
- [ ] **Commit**: `feat(companies): perfil da empresa com completude`

### T3 — Políticas: service, rotas e remoção de regras

- Critérios cobertos: CA-4, CA-5
- Arquivos: `app/knowledge/schemas.py` (`PolicyCreate/Update/Out`,
  `PolicyCategory`), `app/knowledge/service.py` (`create_policy`,
  `list_policies`, `get_policy`, `update_policy`; remover `*_company_rule`),
  `app/knowledge/repository.py`, `app/knowledge/router.py` (rotas
  `/policies`; remover `/rules`), `app/ai/schemas.py`
  (`PlaygroundSourceKind.POLICY`, `COMPANY_PROFILE`; remover `COMPANY_RULE`),
  `tests/test_structured_knowledge.py` (testes de regras viram de políticas),
  `tests/test_knowledge_policies.py`.
- [ ] **Red**: `test_owner_creates_lists_and_updates_policies_ordered_by_priority`,
      `test_policy_archive_and_restore`,
      `test_archived_base_rejects_policy_mutations`,
      `test_policies_are_tenant_isolated`,
      `test_rules_routes_are_gone` (espera 404 em `POST /bases/{id}/rules`).
      Comando: `pytest -q tests/test_knowledge_policies.py`.
- [ ] **Green**: implementação; ajustar chamadores de `CompanyRule`
      (`retrieval.py`, `structured_indexing.py`, `onboarding.py`,
      `seed_*`) só o suficiente para importar; comportamento final em T10.
- [ ] **Refactor**: `_policy_out` espelhando `_faq_out`.
- [ ] **Commit**: `feat(knowledge): políticas visíveis ao cliente substituem regras`

### T4 — Base principal

- Critérios cobertos: CA-6
- Arquivos: `app/knowledge/service.py` (`ensure_primary_base`, regra de
  arquivamento, `update` aceitando `is_primary`), `app/knowledge/schemas.py`
  (`KnowledgeBaseUpdate.is_primary`, `KnowledgeBaseOut.is_primary`),
  `tests/test_knowledge_bases.py`.
- [ ] **Red**: `test_ensure_primary_base_creates_once_with_unique_name`,
      `test_patch_is_primary_moves_mark`,
      `test_archiving_primary_base_is_rejected_409`.
- [ ] **Green**: implementação.
- [ ] **Refactor**: nome alternativo `Conhecimento principal (2)` coberto por
      teste.
- [ ] **Commit**: `feat(knowledge): base principal por company`

### T5 — Campos de comportamento e refinamento do Agent

- Critérios cobertos: CA-7, CA-14 (parte do prompt)
- Arquivos: `app/agents/schemas.py` (campos + validador de
  `profile_excluded_fields` contra `PROFILE_FIELDS`), `app/agents/service.py`
  (`_serialized`, change requests), `app/ai/context_builder.py` (linhas de
  comportamento, `profile_extra_context`, filtro de fontes
  `company_profile`), `tests/test_agents.py`,
  `tests/test_agent_change_requests.py`, `tests/test_ai_playground.py`.
- [ ] **Red**: `test_create_agent_accepts_behavior_fields`,
      `test_patch_rejects_unknown_profile_field_422`,
      `test_change_request_applies_behavior_fields`,
      `test_prompt_contains_never_promise_line` (provider fake inspeciona
      prompt).
- [ ] **Green**: implementação.
- [ ] **Refactor**: função `behavior_lines(agent) -> list[str]` em
      `context_builder` para reuso em 0005.
- [ ] **Commit**: `feat(agents): campos de comportamento e refinamento por agent`

### T6 — Template v2 com `target` e `scope`

- Critérios cobertos: CA-8
- Arquivos: `app/knowledge/onboarding_templates/default_business_v2.json`,
  `app/knowledge/onboarding_templates.py` (`OnboardingTarget`, `scope`,
  validação de `target.field`), `tests/test_knowledge_onboarding.py`.
- [ ] **Red**: `test_default_v2_template_loads_with_targets`,
      `test_template_with_unknown_target_field_fails` (grava JSON inválido em
      `tmp_path` e usa `TEMPLATES_DIR` monkeypatched),
      `test_v2_has_customer_policies_section_and_agent_scope`.
- [ ] **Green**: JSON + validação.
- [ ] **Refactor**: constantes `AGENT_BEHAVIOR_FIELDS` em `agents/schemas.py`
      reutilizadas pela validação.
- [ ] **Commit**: `feat(onboarding): template v2 com destinos executáveis`

### T7 — Preview roteado por `target`

- Critérios cobertos: CA-9
- Arquivos: `app/knowledge/onboarding.py` (`build_onboarding_preview(answers,
  template)`), `app/knowledge/schemas.py` (`KnowledgeOnboardingPreviewOut`
  sem `rules`, com `company_profile`, `policies`, `agent_behavior`),
  `tests/test_knowledge_onboarding.py`.
- [ ] **Red**: `test_preview_routes_answers_by_target`,
      `test_preview_has_no_synthetic_identity_faq`,
      `test_preview_completion_score_formula`.
- [ ] **Green**: reescrita do preview dirigida pelo template.
- [ ] **Refactor**: remover helpers de FAQ sintética.
- [ ] **Commit**: `feat(onboarding): preview por destino`

### T8 — Publicação por destino

- Critérios cobertos: CA-10, CA-11
- Arquivos: `app/knowledge/service.py` (`publish_onboarding_run`,
  `create_onboarding_run` só v2, `KnowledgeOnboardingPublishOut.
  agent_behavior_pending`), `tests/test_knowledge_onboarding_api.py`.
- [ ] **Red**: `test_publish_v2_writes_profile_with_merge`,
      `test_publish_creates_policies_tracked_by_source_code_and_updates_on_revision`,
      `test_publish_reports_agent_behavior_pending`,
      `test_publish_v1_draft_is_rejected_409`,
      `test_create_run_v1_is_rejected_422`.
- [ ] **Green**: implementação.
- [ ] **Refactor**: extrair `_publish_policies`, `_publish_faqs`,
      `_publish_catalog` do loop único atual.
- [ ] **Commit**: `feat(onboarding): publicação em perfil, políticas e base`

### T9 — Migração de dados

- Critérios cobertos: CA-12
- Arquivos: a migration de T1 (`_migrate_data()` preenchida),
  `tests/test_migration_0003.py`.
- [ ] **Red**: `test_migration_moves_rules_and_synthetic_faqs` com os
      cenários (a)–(d) da SPEC §7: `alembic downgrade <rev_anterior>`, seed
      via SQL puro (tabelas antigas), `alembic upgrade head`, asserções.
      Marcar `@pytest.mark.migration` e rodar no fim da suíte (ordem via
      nome do arquivo ou `pytest-order` não é necessário: o teste restaura
      `head` ao final em `finally`, mesmo em falha). Comando:
      `pytest -q -m migration tests/test_migration_0003.py`. Falha esperada:
      asserções sobre Agent/Perfil vazios porque `_migrate_data()` ainda não
      faz nada.
- [ ] **Green**: SQL/ops na migration.
- [ ] **Refactor**: mapa de parsing das regras `agent.*` em função testada
      isoladamente (`test_parse_legacy_boundaries_rule`).
- [ ] **Commit**: `feat(migration): converte regras em políticas e comportamento`

### T10 — Indexação e retrieval com Perfil e políticas

- Critérios cobertos: CA-13
- Arquivos: `app/knowledge/structured_indexing.py` (fontes
  `company_profile` na Base principal, `policy`), `app/ai/retrieval.py`
  (políticas como evidência; `rules` preenchido com políticas até 0005;
  filtro `profile_excluded_fields`), `tests/test_structured_knowledge.py`,
  `tests/test_vector_retrieval.py`, `tests/test_ai_playground.py`.
- [ ] **Red**: `test_index_primary_base_generates_profile_sources`,
      `test_structured_search_returns_policies_in_rules_not_evidence`,
      `test_profile_sources_reach_agent_not_linked_to_primary_base`,
      `test_structured_search_hides_excluded_profile_fields`. Comando:
      `pytest -q tests/test_structured_knowledge.py -k "profile or policies"`.
      Falha esperada: `ValueError` ao converter `company_profile` em
      `KnowledgeKind` e nenhuma fonte `company_profile` retornada.
- [ ] **Green**: implementação.
- [ ] **Refactor**: `_profile_drafts(profile, base)` separado.
- [ ] **Commit**: `feat(ai): perfil e políticas no índice e no retrieval`

### T11 — Seeds e scripts

- Critérios cobertos: suporte a CA-13 manual
- Arquivos: `scripts/seed_barbershop_knowledge_demo.py`,
  `scripts/seed_scheduling_demo.py`, `scripts/debug_agent_message.py`.
- [ ] **Red**: `tests/test_seed_scripts.py::test_barbershop_seed_creates_profile_and_policies`
      (executa a função de seed contra o banco de teste).
- [ ] **Green**: seeds gravam Perfil e políticas.
- [ ] **Refactor**: nenhum.
- [ ] **Commit**: `chore(scripts): seeds com perfil e políticas`

### T12 — Frontend mínimo

- Critérios cobertos: CA-15
- Arquivos: `src/api/types.ts`, `src/api/knowledge.ts`,
  `src/api/companies.ts`, `src/pages/KnowledgeBasePage.tsx`,
  `src/features/knowledge/KnowledgeItemDialog.tsx`,
  `src/features/agents/AgentForm.tsx`, `src/features/agents/agentForm.ts`,
  `src/pages/SettingsPage.tsx`,
  `src/features/knowledge/KnowledgeOnboardingPanel.tsx`,
  `src/test/specs/features/agents/agentForm.test.ts`,
  `src/test/specs/api/knowledge.test.ts`, `src/test/specs/api/companies.test.ts`.
- [ ] **Red**: `agentForm.test.ts` → "converte campos de comportamento e
      exclusões do perfil"; `knowledge.test.ts` → "lista e cria políticas";
      `companies.test.ts` → "lê e grava o perfil". Comando:
      `npm test -- --run`.
- [ ] **Green**: implementação das telas.
- [ ] **Refactor**: `npm run lint && npm run build`.
- [ ] **Commit**: `feat(frontend): políticas, perfil e comportamento do agent`

### T13 — Documentação

- Critérios cobertos: CA-16
- Arquivos: `docs/API.md`, `docs/backend/MAPA.md`, `docs/features/KNOWLEDGE.md`,
  `docs/features/KNOWLEDGE_ONBOARDING_AND_RAG.md`, `docs/PRODUCT.md`
  (conceito Perfil da Empresa e regra "refinamento é no Agent"),
  `docs/STATE.md`, `docs/HISTORY.md`.
- [ ] Revisão manual contra a SPEC.
- [ ] **Commit**: `docs: perfil da empresa, políticas e destinos do onboarding`

## Desvios do plano

### E2 (guia mestre) — duas migrations lineares em vez de uma

O PLANO previa uma migration criada em T1 e completada em T9. Pela emenda
E2 ela foi dividida:

- **migration A `b141b129d766`** (T1): schema compatível com o código
  anterior. `company_profiles`, `customer_policies`, 7 colunas do Agent,
  `knowledge_bases.is_primary` com índice único parcial e, em
  `structured_knowledge_embeddings`, `id` próprio como PK
  (`gen_random_uuid()`), `knowledge_id` nullable e índice em
  `knowledge_id`. Nada é removido. A troca de PK entrou em A, e não em B,
  porque é compatível (inserções antigas recebem `id` pelo default) e o
  model precisa dela já na T1 para o `alembic check` ficar limpo.
- **migration B `68a3dc740060`** (T9): migração de dados e
  `DROP TABLE company_rules`. Teste `upgrade anterior → A → B → head`.

Consequência: o model `CompanyRule` continua em `knowledge/models.py`,
marcado como legado e sem uso pela aplicação, até a T9. Removê-lo antes
deixaria o `alembic check` sujo (tabela ainda existente) entre T3 e T9.
`KnowledgeKind.COMPANY_RULE`, as rotas e os serviços de regra saem na T3,
como previsto.

A migration A foi ensaiada num banco descartável
(`upgrade → downgrade → upgrade → alembic check`) antes de ser aplicada aos
bancos da worktree; depois de aplicada, não foi mais editada.

### T2 — limite por item nas listas do Perfil

A SPEC limita a quantidade de itens das listas do Perfil, mas não o tamanho
de cada item. `CompanyProfileUpdate` aceita até 300 caracteres por item, o
mesmo limite que a SPEC fixa para as listas do Agent (`handoff_rules`).
Strings são aparadas; string vazia vira nulo e itens vazios saem da lista.

### T3 — transições até T7/T8/T10/T11

- `publish_onboarding_run`: enquanto o preview v1 ainda produz `rules`
  (até T7/T8), elas são publicadas como **políticas** `category=other`,
  rastreadas com `target_kind=policy`. Nenhuma regra é criada após a T3.
- `retrieval`: o bloco `rules` passa a vir das políticas ativas (título +
  conteúdo, por `priority, title`); embeddings `policy` não entram em
  `evidence`; tipos legados do índice (`company_rule`, que só a migration
  B apaga) são ignorados. O comportamento final (Perfil, filtro por Agent)
  é da T10.
- `structured_indexing`: indexa políticas (`kind=policy`) no lugar de regras.
- `scripts/seed_barbershop_knowledge_demo.py`: `RULES` virou `POLICIES`
  (troca mínima para importar sem `CompanyRule`); Perfil e comportamento do
  Agent entram na T11.

### Testes substituídos (comportamento removido pela SPEC)

Sem `skip`/`xfail`. Três testes da base deixaram de existir porque verificavam
comportamento que a SPEC remove; cada um tem substituto equivalente no fluxo
novo:

| Teste removido | Motivo | Substituto |
|---|---|---|
| `test_knowledge_onboarding.py::test_build_onboarding_preview_generates_core_faqs_rules_and_catalog` | §6: sem FAQ sintética e sem `rules` | `test_preview_routes_answers_by_target`, `test_preview_has_no_synthetic_identity_faq` |
| `test_knowledge_onboarding.py::test_build_onboarding_preview_keeps_sparse_answers_reviewable` | idem (esperava FAQ `business.identity` e aviso de regra) | `test_preview_completion_score_formula` (respostas esparsas, `skipped`) |
| `test_structured_knowledge.py::test_owner_creates_lists_and_updates_ordered_company_rules` | §2: regras removidas | `test_owner_creates_lists_and_updates_ordered_policies` (mesmo objetivo) |

### T6/T7 — decisões do executor no template e no preview

- O template v2 foi gerado a partir do v1, mantendo labels, ajudas e
  placeholders. Muda só o destino; em `business.not_served` muda também a
  pergunta, que agora pede fatos dizíveis ao cliente ("O que a empresa não
  atende?"), já que deixou de ser instrução interna. `agent.emoji_usage`
  passou a usar os valores `none|few|moderate`.
- Validação extra no loader: um `target` `agent` só é aceito em seção
  `scope=agent`, e vice-versa. Isso evita publicar comportamento como
  conteúdo da Company.
- `build_onboarding_preview(answers, template)` roteia **por código de
  pergunta**. Para runs v1 (template sem `target`), o roteamento usa os
  `target`s do template atual com o mesmo `code`, assim rascunhos antigos
  continuam com preview legível. A publicação de v1 é bloqueada na T8.
- Respostas que estouram os limites da API (`CompanyProfileUpdate`,
  `AgentUpdate`) são descartadas do preview com motivo em `skipped`, em vez
  de falhar na publicação.
- `emoji_usage` aceita os rótulos livres do v1 ("usar poucos emojis…") e os
  normaliza; valor desconhecido vai para `skipped`.
- `KnowledgeOnboardingTemplateDefinitionOut` passou a expor `scope` por seção
  e `target` por pergunta, que o frontend usa para renderizar só as seções
  `company` (T12).

### T9 — migration B: decisões de dados

- **Regras de comportamento arquivadas também viram políticas arquivadas.**
  A SPEC manda arquivar a regra no passo 3 e converter no passo 4 só as
  "não tratadas". Depois do `DROP TABLE company_rules`, uma linha
  `knowledge.kind='company_rule'` ficaria órfã (o enum não tem mais esse
  valor) e o texto se perderia. Ela vira política `other` **arquivada**:
  invisível ao Agent, texto preservado. As publicações seguem a SPEC
  (`agent_behavior`/`archived`/`target_id` nulo).
- **"Não ofereça:" vai para `not_served` do Perfil em qualquer caso**, não
  só quando a Base tem um único Agent. É fato da Company, e no cenário (b)
  se perderia com a regra arquivada.
- **"Run publicado mais recente" = o mais recente entre os runs que geraram
  as FAQs sintéticas da Company.** O primeiro ensaio expôs a ambiguidade: o
  run mais recente da Company podia ser de outra Base, sem respostas de
  identidade.
- União de `not_served` em ordem determinística (`created_at` da Base).
- Publicações `company_rule` restantes (alvo convertido ou nulo) viram
  `policy`, ou `agent_behavior` quando `agent.*` sem alvo. Nenhum
  `target_kind='company_rule'` sobra.
- Valores copiados respeitam os limites da API (Perfil e Agent).
- O `downgrade()` recria `company_rules` vazia e apaga políticas e
  publicações `policy`/`agent_behavior`, deixando o schema anterior
  consistente para o downgrade da migration A (perda de dados aceita pela
  SPEC).
- A lógica é autocontida: não importa código da aplicação. O parsing
  (`parse_legacy_rule`, `split_items`, `emoji_usage`) tem teste isolado.

Validação:

- `tests/test_migration_0003.py`: `pré-A → A` (dados intactos) `→ B →
  head`, cenários (a)–(d), segunda Company sem dados, índice e
  `alembic check` (`command.check`); `finally` restaura o head.
- **Cópia do banco de dev** (`pg_dump` do `guildbox` para um banco
  descartável): 2 Companies, 1 regra `agent.tone`, 4 publicações de regra,
  9 de FAQ sintética. Resultado: tom copiado para o único Agent da Base,
  regra virou política arquivada, publicações regravadas, FAQs arquivadas,
  Perfil preenchido, uma principal por Company, 4 embeddings apagados com
  Bases `pending`, `alembic check` limpo; `downgrade` até antes da 0003 e
  `upgrade` de novo limpos. A cópia foi apagada; o banco de dev não foi
  alterado.
- Imutabilidade (E2): a revision foi iterada só no banco de teste e na
  cópia descartável, antes do commit e da aplicação ao `guildbox_elm`. O
  ensaio corrigiu a escolha do run e a ordem de `not_served`. Depois de
  aplicada, ela não foi mais editada.

### T10 — Perfil também na busca lexical, com texto sempre atual

- **Busca lexical do Perfil.** A SPEC só fala do índice semântico. Só que a
  migration B arquiva as FAQs sintéticas (que respondiam endereço, horário e
  identidade lexicalmente) e deixa o índice `pending`. Só com busca
  semântica, um Agent deixaria de responder "qual o endereço?" até alguém
  reindexar, uma regressão. As seções do Perfil entram também no ranking
  lexical, como FAQ e catálogo; a seção `identidade` recebe o mesmo reforço
  institucional da antiga FAQ "Quem é a empresa e o que ela oferece?".
- **Texto atual, não o indexado.** Um hit semântico de `company_profile` só
  dá o score; o texto vem do Perfil vigente, já filtrado por
  `profile_excluded_fields`. Seção que ficou vazia ou foi excluída some.
  Assim um Perfil alterado e ainda não reindexado nunca devolve fato antigo.
- `source_id` das fontes do Perfil é determinístico
  (`uuid5(company_id, seção)`) e igual nos dois caminhos, para o merge
  semântico + lexical.
- O conteúdo indexado de cada seção é só `Rótulo: valor` por linha, sem
  cabeçalho, para o filtro por campo funcionar sobre o mesmo texto.
- Sem Base principal ativa, o Perfil não aparece na busca. A fonte precisa
  de uma Base, e a principal é criada na primeira publicação (T8) ou pela
  0004.

### T12 — frontend

- **Baseline do frontend vermelha antes da T12:** 1 falha pré-existente em
  `outbox.test.ts`. Desde `3e42d5d` `outboxApi.listDeliveries` pagina
  (`limit=20&offset=0`) e o teste esperava `limit=200`. Decisão: teste,
  commit separado (`aed12e9`). Lint com 2 avisos pré-existentes
  (`agentAvatars.tsx`, react-refresh), 0 erros: não alterados.
- **TDD parcial na camada HTTP:** `knowledgeApi.listPolicies/createPolicy/
  updatePolicy/updateBase(is_primary)` e `companiesApi.getProfile/
  updateProfile` foram escritos antes dos testes `knowledge.test.ts` ("lista e
  cria políticas", "move a marca de Base principal") e `companies.test.ts`
  ("lê e grava o perfil"), que já passaram de primeira. RED não observado
  nesses três; em `agentForm.test.ts` o RED foi observado.
- `AgentForm`: o tom vindo do onboarding/migração entra como opção quando não
  está na lista sugerida, para não ser exibido como outro valor.
- `KnowledgeBasePage`: além da aba Políticas, selo "Principal" e ação
  "Marcar como principal" (Owner), que usam `PATCH is_primary`.
- `KnowledgeOnboardingPanel`: renderiza só seções `scope=company`;
  respostas de perguntas não exibidas (comportamento) são preservadas ao
  salvar o rascunho; rascunho de template antigo fica somente leitura com
  "Criar nova revisão", que copia as respostas compatíveis por `code`;
  publicação mostra o aviso de `agent_behavior_pending`.
- `SettingsPage`: card "Perfil da empresa" (Owner edita, Operator lê) com
  completude.

## Verificação final

| Verificação | Comando | Resultado | Data |
|---|---|---|---|
| Lint | `ruff check .` | All checks passed! | 2026-10-27 |
| Testes | `pytest -q` | 457 passed, 0 failed | 2026-10-27 |
| Schema | `alembic check` | No new upgrade operations detected; head `68a3dc740060` | 2026-10-27 |
| Frontend | `npm run lint && npm test -- --run && npm run build` | lint 0 erros (2 avisos pré-existentes); 48 passed; build ok | 2026-10-27 |

| Critério | Evidência (teste ou passo manual) | Resultado |
|---|---|---|
| CA-1 | `test_company_profile.py::test_profile_is_created_empty_on_first_read` | ✅ |
| CA-2 | `test_owner_updates_profile_and_bumps_version_once`, `test_operator_cannot_update_profile`, `test_profile_is_tenant_isolated` | ✅ |
| CA-3 | `test_profile_completion_weights` (13 casos) + `..._is_100_when_all_scored_fields_are_filled` | ✅ |
| CA-4 | `test_knowledge_policies.py` (6 testes) | ✅ |
| CA-5 | `test_rules_routes_are_gone`; `KnowledgeKind.COMPANY_RULE`/`CompanyRule` inexistentes em `app/` (só o campo descritivo `destinations` do template v1) | ✅ |
| CA-6 | `test_knowledge_bases.py` (6 testes de Base principal) | ✅ |
| CA-7 | `test_agents.py` (5), `test_agent_change_requests.py` (2) | ✅ |
| CA-8 | `test_knowledge_onboarding.py` (template v2 + 7 casos de `target` inválido + `target` obrigatório) | ✅ |
| CA-9 | `test_knowledge_onboarding.py` (preview por destino, sem FAQ sintética, fórmula) | ✅ |
| CA-10 | `test_knowledge_onboarding_api.py` (merge do Perfil, políticas por `source_code`, `agent_behavior_pending`, Base principal) | ✅ |
| CA-11 | `test_publish_v1_draft_is_rejected_409`, `test_create_run_v1_is_rejected_422` | ✅ |
| CA-12 | `test_migration_0003.py` (pré-A → A → B → head, cenários (a)–(d), `command.check`) + ensaio em cópia do dev | ✅ |
| CA-13 | `test_structured_knowledge.py` (8 testes de Perfil/políticas) | ✅ |
| CA-14 | `test_prompt_contains_never_promise_line` | ✅ |
| CA-15 | lint/test/build verdes; `agentForm.test.ts`, `knowledge.test.ts`, `companies.test.ts` | ✅ (RED não observado na camada HTTP; ver Desvios T12) |
| CA-16 | `API.md` §4/§6/§7, `backend/MAPA.md`, `features/KNOWLEDGE.md`, `KNOWLEDGE_ONBOARDING_AND_RAG.md`, `PRODUCT.md`, `TECNICO.md`, `STATE.md`, `HISTORY.md`, `ROADMAP.md`, `QUADRO.md` | ✅ |

## Encerramento

- [x] `docs/STATE.md`
- [x] documento da funcionalidade (`features/KNOWLEDGE.md`, `KNOWLEDGE_ONBOARDING_AND_RAG.md`)
- [x] `docs/API.md`
- [x] `docs/backend/MAPA.md` (e `TECNICO.md`, `PRODUCT.md`)
- [x] `docs/ROADMAP.md` (K1 item 2, K3 item 5 e K4 item 8)
- [x] entrada em `docs/HISTORY.md`
- [ ] merge em `main` e branch apagada — **não se aplica neste ciclo** (guia mestre: NO MERGE)
- [x] `docs/planning/QUADRO.md` atualizado
