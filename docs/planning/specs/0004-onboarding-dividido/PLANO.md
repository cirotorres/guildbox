# 0004 — Plano de execução

| Campo | Valor |
|---|---|
| Spec | [SPEC.md](SPEC.md) |
| Branch | `feat/0004-onboarding-dividido` (executada em `feat/refactor-0002-0009`, ver guia mestre) |
| Iniciado em | 2026-10-27 |
| Concluído em | 2026-10-27 (verde na branch de refatoração; sem merge) |

## Baseline

| Verificação | Comando | Resultado | Data |
|---|---|---|---|
| Lint | `ruff check .` | All checks passed! | 2026-10-27 |
| Testes | `pytest -q` | 457 passed (HEAD verde da 0003, `ca0ae10`) | 2026-10-27 |
| Schema | `alembic check` | sem diferenças; head `68a3dc740060` | 2026-10-27 |
| Frontend | `npm run lint && npm test -- --run && npm run build` | lint 0 erros (2 avisos pré-existentes); 48 passed; build ok | 2026-10-27 |

Convenção dos passos **Red**: quando a tarefa não indicar outro comando, o
comando é `pytest -q <arquivo_de_teste>` (backend) ou
`npm test -- --run <arquivo>` (frontend) e a falha esperada é
`ImportError`/`AttributeError`/404 para símbolo ou rota ainda inexistente, ou
`AssertionError` quando o comportamento muda. Tarefas sem linha **Refactor**
não preveem refatoração.

## Ordem

```text
T1 schema runs ─ T2 rotas da Company ─ T3 revisions ─ T4 publish com Base principal
T5 sugestões ─ T6 criação do Agent com Base padrão e applied_at
T7 componentes compartilhados ─ T8 página Onboarding da Empresa ─ T9 Agent em etapas ─ T10 remoções
T11 docs
```

## Tarefas

### T1 — Schema dos runs

- Critérios cobertos: base para CA-1, CA-1b, CA-8
- Arquivos: `app/knowledge/models.py` (`knowledge_base_id` nullable,
  `published_base_id`, `agent_behavior_applied_at`, índice único parcial de
  rascunho), migration `<rev>_company_scoped_onboarding_runs.py` (arquiva
  rascunhos legados excedentes antes do índice).
- [ ] **Red**: `tests/test_schema_0004.py::test_runs_columns_and_draft_index`
      e `tests/test_migration_0004.py::test_legacy_drafts_are_archived_before_index`
      (`-m migration`). Falha esperada: colunas ausentes; `IntegrityError` ao
      criar o índice com dois rascunhos.
- [ ] **Green**: models + migration.
- [ ] **Refactor**: `alembic check`.
- [ ] **Commit**: `feat(schema): onboarding runs no escopo da company`

### T2 — Rotas de onboarding da Company

- Critérios cobertos: CA-1, CA-5
- Arquivos: `app/knowledge/router.py` (novas rotas; remover as de Base),
  `app/knowledge/service.py` (`create_onboarding_run(db, company, data)`,
  `list_onboarding_runs(db, company)`, `_get_onboarding_run(db, company,
  run_id)`), `app/knowledge/schemas.py` (`KnowledgeOnboardingRunOut` com
  campos novos), `tests/test_knowledge_onboarding_api.py`.
- [ ] **Red**: `test_create_company_run_without_base`,
      `test_second_draft_is_rejected_with_draft_id`,
      `test_base_scoped_run_routes_are_gone`,
      `test_list_includes_legacy_runs_with_base_id`.
- [ ] **Green**: implementação.
- [ ] **Refactor**: nenhum.
- [ ] **Commit**: `feat(onboarding): runs por company`

### T3 — Revisões

- Critérios cobertos: CA-4
- Arquivos: `app/knowledge/service.py::create_onboarding_revision`,
  `app/knowledge/router.py`, testes.
- [ ] **Red**: `test_revision_copies_answers_from_published_run`,
      `test_revision_of_unpublished_run_is_409`.
- [ ] **Green**: implementação.
- [ ] **Commit**: `feat(onboarding): nova revisão pelo backend`

### T4 — Publicação na Base principal

- Critérios cobertos: CA-2, CA-3
- Arquivos: `app/knowledge/service.py::publish_onboarding_run` (usa
  `ensure_primary_base` quando `knowledge_base_id` nulo; grava
  `published_base_id`), testes.
- [ ] **Red**: `test_publish_creates_primary_base_when_missing`,
      `test_publish_reuses_existing_primary_base`.
- [ ] **Green**: implementação.
- [ ] **Commit**: `feat(onboarding): publica na base principal`

### T5 — Sugestões para o Agent

- Critérios cobertos: CA-6
- Arquivos: `app/agents/suggestions.py` (novo, templates pt-BR
  determinísticos), `app/agents/schemas.py` (`AgentSuggestionsOut`),
  `app/agents/router.py` (`GET /agents/suggestions`, declarar **antes** de
  `/{agent_id}`), `tests/test_agent_suggestions.py`.
- [ ] **Red**: `test_suggestions_use_profile_fields`,
      `test_suggestions_unavailable_with_empty_profile`.
- [ ] **Green**: implementação.
- [ ] **Commit**: `feat(agents): sugestões a partir do perfil`

### T6 — Criação do Agent com Base padrão e `applied_at`

- Critérios cobertos: CA-7, CA-8
- Arquivos: `app/agents/schemas.py` (`AgentCreate.knowledge_base_ids`),
  `app/agents/service.py` (`create_agent` associa principal; `update_agent`
  e `create_agent` marcam `agent_behavior_applied_at` no run publicado mais
  recente com pendência), `tests/test_agents.py`.
- [ ] **Red**: `test_create_agent_associates_primary_base_by_default`,
      `test_create_agent_respects_explicit_bases_and_rejects_foreign`,
      `test_apply_onboarding_run_id_marks_behavior_applied`,
      `test_saving_agent_without_apply_keeps_pending`,
      `test_apply_onboarding_run_id_foreign_company_is_404`.
- [ ] **Green**: implementação.
- [ ] **Commit**: `feat(agents): base principal padrão e aplicação do comportamento`

### T7 — Componentes compartilhados do onboarding

- Critérios cobertos: CA-9, CA-10 (base)
- Arquivos: `src/features/onboarding/OnboardingQuestionField.tsx`,
  `src/features/onboarding/OnboardingPreview.tsx`,
  `src/features/onboarding/useOnboardingRun.ts`, `src/api/knowledge.ts`
  (rotas novas), `src/api/types.ts`,
  `src/test/specs/features/onboarding/OnboardingQuestionField.test.tsx`,
  `src/test/specs/features/onboarding/useOnboardingRun.test.ts`.
- [ ] **Red**: "renderiza cada tipo de pergunta" (6 casos),
      "salva rascunho com PATCH ao avançar de passo".
- [ ] **Green**: componentes extraídos de `KnowledgeOnboardingPanel.tsx`.
- [ ] **Commit**: `feat(frontend): componentes compartilhados de onboarding`

### T8 — Página Onboarding da Empresa

- Critérios cobertos: CA-9
- Arquivos: `src/pages/OnboardingCompanyPage.tsx`, `src/App.tsx` (rota
  `conhecimento/onboarding`), `src/pages/KnowledgeBasesPage.tsx` (link),
  `src/test/specs/app/OnboardingCompanyPage.test.tsx`.
- [ ] **Red**: "renderiza só seções da empresa" (fixture com seção `agent`),
      "publica e redireciona para a base principal".
- [ ] **Green**: página em passos.
- [ ] **Commit**: `feat(frontend): onboarding da empresa em passos`

### T9 — Agent em etapas com comportamento e sugestões

- Critérios cobertos: CA-9
- Arquivos: `src/features/agents/AgentForm.tsx` (etapas),
  `src/features/agents/AgentBehaviorStep.tsx`,
  `src/pages/NewAgentPage.tsx`, `src/pages/AgentDetailPage.tsx`,
  `src/api/agents.ts` (`suggestions`),
  `src/test/specs/features/agents/AgentBehaviorStep.test.tsx`.
- [ ] **Red**: "renderiza perguntas scope=agent", "usar sugestão preenche o
      campo", "pré-preenche a partir de agent_behavior_pending".
- [ ] **Green**: implementação.
- [ ] **Commit**: `feat(frontend): criação do funcionário em etapas`

### T10 — Remoções e textos

- Critérios cobertos: CA-11
- Arquivos: remover `KnowledgeOnboardingPanel.tsx`; `KnowledgeBasePage.tsx`
  (aba vira cartão); `AgentDetailPage.tsx` (texto F4 removido).
- [ ] **Red**: teste de `KnowledgeBasePage` garante ausência do painel e
      presença do cartão quando `is_primary`.
- [ ] **Green**: remoção; `npm run lint && npm run build`.
- [ ] **Commit**: `refactor(frontend): remove painel antigo de onboarding`

### T11 — Documentação

- Critérios cobertos: CA-12
- Arquivos: `docs/API.md` §6 e §7, `docs/features/KNOWLEDGE_ONBOARDING_AND_RAG.md`,
  `docs/STATE.md`, `docs/HISTORY.md`, `docs/backend/MAPA.md`.
- [ ] **Commit**: `docs: onboarding dividido`

## Desvios do plano

### T1 — migration única com passo de dados

A SPEC pede arquivar os rascunhos excedentes **antes** do índice único, o que
amarra dados e schema na mesma revision (`298487d00b28`). A E2 do guia mestre
é específica da 0003; aqui a ordem dentro da revision resolve, porque nada
é destrutivo além do arquivamento pedido. Decisões:

- runs já publicados recebem `published_base_id = knowledge_base_id`, para que
  a listagem da Company mostre onde cada um foi publicado;
- `downgrade()` devolve uma Base a runs sem Base (a de publicação ou a
  principal) e apaga os que não têm nenhuma; o arquivamento não é desfeito.
  Ensaiado num banco descartável (Company com principal: run recebe a Base;
  Company sem Base: run apagado) antes de aplicar ao `guildbox_elm`.

### T2+T4 — um ciclo só

Runs da Company não têm Base; sem a Base alvo da T4 (`ensure_primary_base`)
a publicação pelas rotas novas não funciona. As duas tarefas foram
implementadas e commitadas juntas (`45a452d`); os testes da T4
(`test_publish_creates_primary_base_when_missing`,
`test_publish_reuses_existing_primary_base`) fizeram parte do mesmo RED.
Decisões:

- rascunho legado (v2, com `knowledge_base_id`) publica na própria Base,
  como na 0003; runs novos publicam na principal;
- 409 de rascunho existente usa `detail = {"message", "draft_run_id"}`; para
  isso `DomainError` ganhou `detail` opcional (compatível com o formato
  antigo);
- `agent_behavior_pending` é derivado (publicado, com `agent_behavior` no
  preview e sem `agent_behavior_applied_at`);
- PATCH em run arquivado também responde 409.

### T3 — revisão de run v1

`/revisions` copia as respostas do run publicado; códigos que o template
atual não conhece (runs v1) são descartados. Para runs v2 as respostas são
idênticas (CA-4).

### T6 — decisões

- `apply_onboarding_run_id` é validado antes de qualquer gravação (404 para
  outro tenant, sem criar o Agent); run não publicado responde 409; aplicar
  de novo é idempotente (mantém o primeiro `agent_behavior_applied_at`).
  Fica fora das change requests (`AgentProposedChanges` o rejeita).
- `knowledge_base_ids: []` explícito respeita a lista e não cria Base.
- `PATCH` só com `apply_onboarding_run_id` marca o run sem incrementar
  `config_version`.
- Três testes de `test_knowledge_bases.py` supunham "Agent nasce sem Base",
  comportamento que a SPEC §4 substitui. As asserções foram alinhadas
  mantendo o objetivo (isolamento entre Companies, bloqueio de arquivamento,
  proposta aplicada só após aprovação).

### T7–T10 — frontend

- `useOnboardingRun` gera o preview ao entrar na Revisão dentro do próprio
  `goToStep`, com o run recém-salvo, e não num efeito da página: um efeito
  com closure antiga poderia criar um segundo rascunho.
- Pré-preenchimento do comportamento no formulário do Agent roda em
  `useLayoutEffect`. O primeiro desenho com `useEffect` deixava uma janela em
  que um clique (no teste, o chip de nome) enviava o draft sem as respostas
  do onboarding e sobrescrevia o tom; o teste da `NewAgentPage` expôs a
  corrida. Na página de detalhe, "pré-preenchido" e "já aplicado" são
  estados separados, para não reaplicar o mesmo run depois de salvar.
- `AgentBehaviorStep` mantém um tom personalizado (fora das opções do
  template) como opção do select.
- O formulário mantém os campos manuais de comportamento como fallback se o
  template não carregar.
- `KnowledgeBasesSelector` compartilhado: Base principal marcada por padrão
  na criação e travada quando é a única Base.
- Atalho "Contar sobre a empresa" também na Home (a 0007 refina).

## Verificação final

| Verificação | Comando | Resultado | Data |
|---|---|---|---|
| Lint | `ruff check .` | All checks passed! | 2026-10-27 |
| Testes | `pytest -q` | 479 passed, 0 failed | 2026-10-27 |
| Schema | `alembic check` | No new upgrade operations detected; head `298487d00b28` | 2026-10-27 |
| Frontend | `npm run lint && npm test -- --run && npm run build` | lint 0 erros (2 avisos pré-existentes); 68 passed; build ok | 2026-10-27 |

| Critério | Evidência | Resultado |
|---|---|---|
| CA-1 | `test_create_company_run_without_base`, `test_second_draft_is_rejected_with_draft_id` | ✅ |
| CA-2 | `test_publish_creates_primary_base_when_missing` | ✅ |
| CA-3 | `test_publish_reuses_existing_primary_base` | ✅ |
| CA-4 | `test_revision_copies_answers_from_published_run`, `test_revision_of_unpublished_run_is_409`, `..._legacy_v1_run_keeps_compatible_answers` | ✅ |
| CA-5 | `test_base_scoped_run_routes_are_gone`, `test_list_includes_legacy_runs_with_base_id` | ✅ |
| CA-6 | `test_agent_suggestions.py` (3) | ✅ |
| CA-7 | `test_create_agent_associates_primary_base_by_default`, `..._respects_explicit_bases_and_rejects_foreign` | ✅ |
| CA-8 | `test_apply_onboarding_run_id_marks_behavior_applied`, `test_patch_with_apply_...`, `test_saving_agent_without_apply_keeps_pending`, `..._foreign_company_is_404`, `..._unpublished_..._409` | ✅ |
| CA-1b | `test_migration_0004.py` | ✅ |
| CA-9 | `OnboardingCompanyPage.test.tsx` ("renderiza só seções da empresa"), `NewAgentPage.test.tsx` ("renderiza perguntas scope=agent na etapa 2…"), `AgentBehaviorStep.test.tsx` | ✅ |
| CA-10 | `useOnboardingRun.test.tsx` ("salva rascunho com PATCH ao avançar de passo") | ✅ |
| CA-11 | `KnowledgeOnboardingPanel.tsx` removido; `KnowledgeBasePage.test.tsx`; lint/test/build verdes | ✅ |
| CA-12 | `API.md` §6/§7, `KNOWLEDGE_ONBOARDING_AND_RAG.md` (K4.5), `STATE.md`, `HISTORY.md`, `MAPA.md`, `TECNICO.md`, `ROADMAP.md`, `QUADRO.md` | ✅ |

## Encerramento

- [x] `docs/STATE.md`
- [x] documento da funcionalidade (`KNOWLEDGE_ONBOARDING_AND_RAG.md`)
- [x] `docs/API.md`
- [x] `docs/backend/MAPA.md` (e `TECNICO.md`)
- [x] `docs/ROADMAP.md` (K4 itens 1 e 9; item 8 já concluído na 0003)
- [x] entrada em `docs/HISTORY.md`
- [ ] merge em `main` e branch apagada — **não se aplica neste ciclo** (guia mestre: NO MERGE)
- [x] `docs/planning/QUADRO.md` atualizado
