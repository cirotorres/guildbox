# GuildBox — Handoff de ciclo

## Identificação

| Campo | Valor |
|---|---|
| Ciclo | 1 — Fundação operacional (0002, 0003, 0004, 0007) |
| Data | 2026-10-27 |
| Branch | `hfi/afdbb568-9e90-44f7-a37c-a09f90809314/elm` (ver "Atenção: worktree e branch") |
| Worktree | `/home/ciro/.cache/claude-hfi/-home-ciro-dev-prog-guildbox-refactor-0002-0009/elm` |
| Base commit | `7c7212b9e71535fa06db1a6f9b467dd74361f1fd` (mesmo HEAD de `feat/refactor-0002-0009` ao iniciar) |
| HEAD final | commit deste handoff (o anterior é `fb38a7c`; ver `git log`) |
| Executor | Claude (sessão de execução do Ciclo 1) |

### Atenção: worktree e branch

O pedido indicava a worktree `/home/ciro/dev/prog/guildbox-refactor-0002-0009`
(branch `feat/refactor-0002-0009`). Esta sessão roda numa worktree isolada
criada pelo ambiente de execução, que proíbe mudar de diretório para outra
worktree. Ela partiu **exatamente do mesmo commit** (`7c7212b`, árvore limpa).
Todo o trabalho do Ciclo 1 está na branch
`hfi/afdbb568-9e90-44f7-a37c-a09f90809314/elm`.

`feat/refactor-0002-0009` **continua em `7c7212b`** e não foi tocada (ela
está em checkout em outra worktree). Para levar o Ciclo 1 para ela, um
fast-forward local resolve, porque o histórico é linear a partir de
`7c7212b`. Não foi feito: é decisão do responsável, e mexer na branch de
outra worktree não estava autorizado. Exemplo, a rodar na worktree
`guildbox-refactor-0002-0009`:

```bash
git merge --ff-only hfi/afdbb568-9e90-44f7-a37c-a09f90809314/elm
```

### Ambiente local isolado desta execução

- Bancos próprios no container `guildbox-pg-dev`: `guildbox_elm` (dev) e
  `guildbox_elm_test` (testes). Os bancos `guildbox`/`guildbox_test` e os da
  sessão irmã (`guildbox_oak*`) não foram usados para escrita.
- `backend/.venv` próprio, com as mesmas versões da venv da raiz (a da raiz é
  editável e apontaria para o código da raiz).
- `frontend/node_modules` instalado por `npm ci` (lockfile).
- `.env` derivado de `.env.example` (só as URLs de banco trocadas). A
  variante de desenvolvimento (cópia do `.env` da raiz com bancos `elm`) fica
  **fora do repositório**, em
  `/home/ciro/.cache/claude-hfi/-home-ciro-dev-prog-guildbox-refactor-0002-0009/elm-env/`
  (permissão 600).
- Observado e não alterado: no ambiente Docker de dev, o container Redis está
  em loop de reinício e o worker não alcança `redis:6379`. Fora do escopo do
  ciclo.

## Escopo executado

- Specs concluídas: **0002**, **0003**, **0004**, **0007** (todas verdes na
  branch; nenhuma integrada em `main`).
- Specs parciais: nenhuma.
- Specs não iniciadas: 0005, 0006, 0008, 0009 (Ciclo 2).
- Emendas do guia aplicadas: **E1** (baseline re-medida no HEAD real),
  **E2** (0003 em duas migrations lineares A → B), **E4** (recuperação de
  reindexação órfã na 0007). E3, E5 e E6 são do Ciclo 2.

## Resultado por spec

| Spec | Status | Principais mudanças | Evidência |
|---|---|---|---|
| 0002 Baseline verde | concluída | suíte independente do `.env` e sem rede (`conftest` fixa ambiente, transporte que falha, embeddings determinísticos); 26 falhas resolvidas (2 ambiente, 18 teste, 4 código); ruff limpo | 348/26 → 380/0 nas duas variantes de `.env`; `test_conftest_isolation.py`; PLANO 0002 §Verificação |
| 0003 Perfil, políticas e comportamento | concluída | `company_profiles` + `GET/PUT /companies/me/profile`; políticas (`kind=policy`, `/policies`) no lugar de regras; Base principal; 7 campos de comportamento/refinamento no Agent e no prompt; template v2 com `target`; preview/publicação por destino; migração de dados; Perfil no índice e no retrieval (semântico + lexical); frontend mínimo | 457/0; CA-1..CA-16 no PLANO 0003; `test_migration_0003.py` + ensaio em cópia do banco de dev |
| 0004 Onboarding dividido | concluída | runs da Company (`/knowledge/onboarding-runs*`), um rascunho por Company, revisões, publicação na principal; `GET /agents/suggestions`; Base principal padrão no Agent; `apply_onboarding_run_id`; página "Contar sobre a empresa" em passos; Agent em 3 etapas; painel antigo removido | 479/0; CA-1..CA-12 no PLANO 0004; `test_migration_0004.py` |
| 0007 Pipeline do novato | concluída | `GET /companies/me/readiness`; reindexação automática por job (envio único por requisição, debounce por versão, erro gravado); recuperação de órfãos (E4); `POST /knowledge/bases/primary`; `structured-index` 202; Home com "Primeiros passos"; confirmação antes de ativar; indicador "Atualizando conhecimento…" | 506/0; CA-1..CA-14 e E4 no PLANO 0007 |

## Commits

| Commit | Tarefa/spec | Descrição |
|---|---|---|
| `31e9bbc` | 0002/T1 (+T2, E1) | suíte independente do `.env` e sem rede; registro da baseline re-medida |
| `d60fd16` | 0002/T3 (+T4) | alinha expectativas de FAQ direta, esclarecimento, agenda V1/V2, Zernio, API |
| `f72754e` | 0002/T5 | data numérica com hora conta como operação de agenda (item 14) |
| `d2e762f` | 0002/T6 | "15 horas", serviço definido sem descartar oferta, ambiguidade de serviço |
| `b091276` | 0002/T7 | item 24 e ruff limpo |
| `f456180` | 0002/T8 | docs da baseline verde |
| `63f8617` | 0003/T1 | migration A (schema) |
| `ad61300` | 0003/T2 | Perfil da Empresa |
| `0bad0f2` | 0003/T3 | políticas substituem regras |
| `77a8be5` | 0003/T4 | Base principal |
| `a930ad0` | 0003/T5 | comportamento e refinamento do Agent |
| `e14bdb1` | 0003/T6 | template v2 |
| `dbe2308` | 0003/T7 | preview por destino |
| `dd98362` | 0003/T8 | publicação por destino |
| `3f501dd` | 0003/T9 | migration B (dados) |
| `68c7f89` | 0003/T10 | Perfil e políticas no índice/retrieval |
| `46c68a1` | 0003/T11 | seeds |
| `aed12e9` | autocorreção (frontend) | teste do outbox alinhado à paginação (baseline do frontend) |
| `92cbc91` | 0003/T12 | frontend mínimo |
| `ca0ae10` | 0003/T13 | docs |
| `d6d3d89` | 0004/T1 | migration de runs da Company |
| `45a452d` | 0004/T2+T4 | rotas da Company e publicação na principal |
| `8dd84ef` | 0004/T3 | revisões |
| `e792b64` | 0004/T5 | sugestões |
| `65e7b7b` | 0004/T6 | Base principal padrão e `apply_onboarding_run_id` |
| `d82903b` | 0004/T7 | componentes compartilhados de onboarding |
| `eac6246` | 0004/T8 | página Onboarding da Empresa |
| `b339d4f` | 0004/T9 | Agent em etapas |
| `e10cc10` | 0004/T10 | remoção do painel antigo |
| `ceb758d` | 0004/T11 | docs |
| `cbac4ea` | 0007/T3 | estados de indexação e colunas (E4) |
| `862b82f` | 0007/T1 | prontidão |
| `c34f079` | 0007/T2 | `POST /knowledge/bases/primary` |
| `bacdf7c` | 0007/T4 + E4 | reindexação por job e recuperação de órfãos |
| `972ce00` | 0007/T5 | endpoint 202 |
| `6064417` | 0007/T6 | Home com primeiros passos |
| `53104dd` | 0007/T7 | ativação consciente e Base principal no Agent |
| `abab69e` | 0007/T8 | indicador de indexação e selo principal |
| `1abffa8` | 0007/T9 | docs |
| `fb38a7c` | 0003 (registro) | testes substituídos por comportamento removido |
| (este) | Ciclo 1 | handoff + correção de hash no PLANO 0007 |

## Migrations

| Revision | Depende de | Tipo | Objetivo | Teste |
|---|---|---|---|---|
| `b141b129d766` | `b6a4f8d2c913` | schema (A da E2) | `company_profiles`, `customer_policies`, 7 colunas do Agent, `knowledge_bases.is_primary` + índice único parcial, `structured_knowledge_embeddings.id` PK e `knowledge_id` nullable | `test_schema_0003.py`, `test_migration_0003.py` (pré-A → A com dados intactos) |
| `68a3dc740060` | `b141b129d766` | dados + drop (B da E2) | Base principal por Company; regras `agent.*` → Agent (Base com 1 Agent) e "Não ofereça" → Perfil; demais regras → políticas (as arquivadas também); FAQs sintéticas → Perfil e arquivadas; índice das Bases afetadas zerado; `DROP TABLE company_rules` | `test_migration_0003.py` (A → B → head, cenários a–d); ensaio em cópia do banco de dev |
| `298487d00b28` | `68a3dc740060` | schema + dados | runs da Company (`knowledge_base_id` nullable, `published_base_id`, `agent_behavior_applied_at`); arquiva rascunhos excedentes antes do índice de rascunho único | `test_schema_0004.py`, `test_migration_0004.py`; downgrade com run sem Base ensaiado em banco descartável |
| `ba8b08f2edcc` | `298487d00b28` | schema | `structured_index_error`, `structured_index_requested_at`, `structured_index_started_at` | `test_schema_0007.py`; upgrade/downgrade/upgrade no banco de teste |

Confirmar explicitamente:

- [x] nenhuma revision aplicada foi reescrita depois: cada arquivo novo em
  `backend/migrations/versions/` tem exatamente 1 commit
  (`git log --format=%h -- <arquivo> | wc -l` = 1 para as quatro). A
  migration B foi iterada só no banco de teste e numa cópia descartável
  antes do commit e da aplicação ao `guildbox_elm`.
- [x] upgrade até head funciona: `guildbox_elm` e `guildbox_elm_test` em
  `ba8b08f2edcc (head)`; os testes de migration descem até antes da 0003 e
  sobem até o head.
- [x] `alembic check` está limpo: "No new upgrade operations detected."

## Autocorreções

| Problema encontrado | Causa raiz | Correção | Teste/evidência |
|---|---|---|---|
| Itens 2, 7–12, 25, 26 da 0002 atribuídos pela SPEC à FAQ direta | frases com "horário" caem em `appointment_ambiguous` → `clarification_required` (comportamento documentado) | testes trocam a frase por perguntas que chegam ao modelo, mantendo o objetivo | PLANO 0002, Desvios T3/T4 |
| Item 14 (extractor) | policy não reconhecia data numérica + hora no texto enriquecido | novo padrão em `looks_like_scheduling_operation`; teste com data relativa | `f72754e` |
| Itens 21–23 | "15 horas" com espaço; oferta descartada ao definir serviço pela 1ª vez; escolha silenciosa entre serviços equivalentes | regex, regra de troca de serviço, `_services_covering_all_terms` | `d2e762f` |
| Falha pré-existente no frontend (`outbox.test.ts`) | cliente pagina desde `3e42d5d`; teste esperava `limit=200` | teste alinhado | `aed12e9` |
| Migration B: run errado e ordem não determinística | "run publicado mais recente" ambíguo; união ordenada por UUID | run mais recente entre os que geraram FAQs sintéticas; ordem por `created_at` da Base (antes de congelar) | `test_migration_0003.py` |
| Prefill do comportamento sobrescrito por clique | `useEffect` deixava janela antes do prefill | `useLayoutEffect`; "pré-preenchido" separado de "aplicado" | `NewAgentPage.test.tsx` |
| Preview da Revisão podia criar 2º rascunho | efeito com closure antiga | preview gerado no `goToStep` com o run recém-salvo | `useOnboardingRun.test.tsx` |
| Testes de Bases supunham Agent sem Base | SPEC 0004 §4 associa a principal por padrão | asserções alinhadas com o mesmo objetivo | `65e7b7b` |
| Arquivo RED da T1 da 0007 entrou no commit da T3 | cadeia `pytest \| tail` sem `pipefail` | commit local refeito sem o arquivo (`1c75fa0` → `cbac4ea`); cadeias passam a usar `pipefail` | PLANO 0007, Desvios |

## Desvios dos PLANOs

| Spec/tarefa | Plano original | Implementado | Motivo |
|---|---|---|---|
| 0002/T1 | lista de variáveis fixadas da SPEC | lista ampliada (Zernio, Resend, chaves dos provedores dedicados, Redis em porta fechada) | o `.env` de dev tem `zernio_auto` e chave real; a suíte não pode alcançar Zernio/Redis |
| 0002/T4 | item 12 esperado como código | teste | pipeline já propaga a exceção; causa era `clarification_required` |
| 0002/T3 item 15 | teste | teste com `# TODO 0002: ver QUADRO` | lacuna da V1 ("pode ser com a Ana" sem oferta) levada à candidata de agenda |
| 0003 (E2) | uma migration criada em T1 e completada em T9 | migration A (schema) + B (dados) | emenda E2; model `CompanyRule` legado até B |
| 0003/T3 | regras removidas | publish v1 transitório publica `rules` como políticas até T7/T8 | sem regra após a T3 |
| 0003/T7 | preview com template | rascunhos v1 roteados pelos `target` do v2 por `code`; respostas fora de limite descartadas com motivo | runs antigos legíveis e publicação sem erro de limite |
| 0003/T9 | arquivar regras `agent.*` e converter só "não tratadas" | regras arquivadas também viram políticas arquivadas; "Não ofereça" → Perfil em qualquer caso | sem `kind` órfão e sem perda de texto após o `DROP` |
| 0003/T10 | Perfil só no índice semântico | Perfil também na busca lexical, texto sempre do Perfil vigente | sem regressão antes da reindexação; nunca devolver fato antigo |
| 0003/T12 | TDD em todas as telas | RED não observado nos testes da camada HTTP (API escrita antes dos testes) | registrado com honestidade; RED observado no `agentForm` |
| 0004/T2+T4 | tarefas separadas | um ciclo e um commit | runs da Company não têm Base; publicar exige a principal |
| 0004/T6 | — | `apply_onboarding_run_id` validado antes de gravar, idempotente, fora das change requests; `[]` explícito não cria Base | sem efeito colateral em 404 |
| 0007 | T1 → T2 → T3 | T3 antes de T1 | teste da prontidão depende da coluna de erro |
| 0007/T4 | debounce por versão | Perfil incrementa a versão da Base principal; leitura sem `FOR UPDATE` durante o embedding | pedido do Perfil não podia ser descartado; edições não travam |
| 0007/T5 | 202 enfileira | pedido manual zera `structured_index_version` | "Reindexar"/"Tentar novamente" não são descartados pelo debounce |

## Verificação

### Backend

| Comando | Resultado |
|---|---|
| `ruff check .` | All checks passed! |
| `pytest -q` (`.env` = `.env.example` com bancos `elm`) | **506 passed**, 0 failed, 296,5 s |
| `pytest -q` (`.env` de desenvolvimento) | **506 passed**, 0 failed, 308,5 s, sem chamada externa |
| `alembic check` | No new upgrade operations detected; `alembic heads` = `ba8b08f2edcc (head)` |

### Frontend

| Comando | Resultado |
|---|---|
| `npm run lint` | saída 0; 0 erros, 2 avisos pré-existentes (`agentAvatars.tsx`, react-refresh) |
| `npm test -- --run` | 20 arquivos, **77 passed** |
| `npm run build` | `tsc -b && vite build` ok (`✓ built`) |

### Avaliações adicionais

| Comando/cenário | Resultado |
|---|---|
| Baseline re-medida (E1) no HEAD `7c7212b` | 374 coletados; 348 passed / 26 failed (iguais à tabela histórica); ruff 9 avisos; `alembic check` limpo |
| Isolamento de rede (0002 CA-2) | `test_conftest_isolation.py` (5) verde; chamada não mockada levanta `AIProviderError` em < 1 s |
| Testes de migration 0003 e 0004 | `test_migration_0003.py` (2), `test_migration_0004.py` (1) verdes na suíte completa |
| Recuperação de reindexação (E4) | `test_structured_index_job.py` (16) verde: broker fora do ar, falha entre persistir e enfileirar, `indexing` parada, carência/idempotência, limite/escopo, varredura no fim do job, boot do worker |
| Isolamento multi-tenant das entidades novas | Perfil, políticas, runs da Company, prontidão, fontes do Perfil no retrieval, reconciliador por Company, `apply_onboarding_run_id` de outra Company (404) |
| Migration 0003 em cópia do banco de dev | 2 Companies, 1 regra, 4 publicações de regra, 9 de FAQ sintética → conversão correta; downgrade/upgrade limpos; cópia apagada |
| `skip`/`xfail` adicionados | 0 (backend e frontend) |
| Testes removidos | 3, todos substituídos por comportamento removido pela SPEC 0003 (PLANO 0003, "Testes substituídos") |

## Riscos e pendências

- **Branch:** o Ciclo 1 está em `hfi/afdbb568-…/elm`;
  `feat/refactor-0002-0009` segue em `7c7212b`. O Ciclo 2 deve começar do
  HEAD deste handoff (fast-forward da branch dedicada ou continuação nesta).
- **Worker obrigatório para a reindexação automática.** Sem worker, Bases
  ficam `queued`; a UI mostra o estado e a recuperação reenvia, mas sem worker
  nada indexa. Em ambiente sem worker, use `STRUCTURED_INDEX_AUTO_ENABLED=false`.
  O Redis/worker do Docker de dev local está quebrado (observado, não tocado).
- **`read-repair` em GET** (`/knowledge/bases`, `/knowledge/bases/{id}`,
  `/companies/me/readiness`) faz escrita limitada e idempotente. Foi escolha
  consciente pela falta de agendador; um cron do actor
  `reconcile_structured_indexes` pode substituir esse gatilho no futuro.
- **Lacuna da agenda V1** ("pode ser com a Ana" sem oferta vira assunto
  paralelo), registrada na candidata de agenda do QUADRO. A V1 deve sair na
  0009.
- **Migração de dados validada em cópia do dev**, não em produção (sem acesso,
  por regra do ciclo). Antes de qualquer produção, rodar a migração numa cópia
  de produção.
- **Perfil sem Base principal** não aparece na busca. A principal é criada
  na publicação do onboarding, na criação do Agent ou por
  `POST /knowledge/bases/primary`.
- Dívidas fora do escopo e intactas: `knowledge_onboarding_templates` sem uso,
  `seed_scheduling_demo` sem filtro de Company, outbox sem drainer.
- 0005 (Ciclo 2) vai reescrever os testes de FAQ direta e o bloco `rules`
  transitório (políticas passam a evidência).

## Impacto em dados e schema

- Tabelas novas: `company_profiles`, `customer_policies`. Tabela removida:
  `company_rules` (conteúdo convertido em políticas ou comportamento do Agent;
  nada apagado sem destino).
- `agents`: +7 colunas (defaults seguros). `knowledge_bases`: `is_primary`
  (+ índice único parcial), `structured_index_error`,
  `structured_index_requested_at`, `structured_index_started_at`; status ganha
  `queued`/`indexing`. `structured_knowledge_embeddings`: PK `id`,
  `knowledge_id` nullable. `knowledge_onboarding_runs`: `knowledge_base_id`
  nullable, `published_base_id`, `agent_behavior_applied_at` e índice de
  rascunho único.
- Migração de dados: regras → políticas/Agent/Perfil; FAQs sintéticas →
  Perfil (arquivadas); Base principal marcada; rascunhos excedentes
  arquivados; embeddings das Bases afetadas apagados (índice derivado,
  reconstruível).
- Nenhum dado de produção foi lido ou alterado. O banco de dev da raiz
  (`guildbox`) só foi lido, por `pg_dump`, para o ensaio da migration.

## Rollback/reversão local

- **Schema** (perda de dados aceita pelas SPECs): na worktree,
  `cd backend && ./.venv/bin/alembic downgrade b6a4f8d2c913` volta ao schema
  anterior à 0003. Os downgrades da 0004/0007/0003-B recriam `company_rules`
  vazia, apagam políticas e publicações sem equivalente e devolvem Base aos
  runs da Company quando possível.
- **Código:** a branch deste ciclo parte linearmente de `7c7212b`. Para
  descartar localmente: `git switch` para outra branch e apagar a branch do
  ciclo, ou `git reset --hard 7c7212b` nela. Nada foi publicado.
- **Ambiente:** `DROP DATABASE guildbox_elm; DROP DATABASE guildbox_elm_test;`
  e remover `elm-env/`, `backend/.venv`, `frontend/node_modules`.

## Estado Git final

```text
$ git status --short --branch
## hfi/afdbb568-9e90-44f7-a37c-a09f90809314/elm
(árvore limpa após o commit deste handoff)

$ git log --oneline --decorate -5
<este handoff> docs: handoff do Ciclo 1 (fundação)
fb38a7c docs(0003): registra testes substituídos por comportamento removido
1abffa8 docs: pipeline do novato
abab69e feat(frontend): indicador de indexação e selo de base principal
53104dd feat(frontend): ativação consciente e base principal no agent
```

A lista completa dos 41 commits do ciclo está em "Commits".

Confirmar:

- [x] NO MERGE em `main`: `main` não foi tocada; nenhum merge foi executado.
- [x] NO PUSH: nenhum `git push` foi executado nesta sessão.
- [x] NO DEPLOY: nenhum deploy, build de imagem ou Compose de produção.
- [x] NO alteração em produção: nenhum acesso a ambiente ou dado de produção.
- [x] working tree limpo após o commit deste handoff. Artefatos locais
  ignorados pelo Git: `backend/.env`, `backend/.venv`,
  `frontend/node_modules`, `frontend/dist`.

## Próximo ponto de retomada

- Próxima spec/tarefa: **Ciclo 2, spec 0005 (Prompt e contexto)**, tarefa
  inicial do `PLANO.md` da 0005, depois de ler o guia mestre §4/§10 e a E3.
- Pré-condições: partir do HEAD deste handoff; bancos `guildbox_elm` e
  `guildbox_elm_test` em `ba8b08f2edcc`; `.env` derivado de `.env.example`;
  venv e `node_modules` instalados; baseline verde reconfirmada.
- Comando/teste inicial:

```bash
cd backend && ./.venv/bin/ruff check . && ./.venv/bin/pytest -q && ./.venv/bin/alembic check
cd ../frontend && npm run lint && npm test -- --run && npm run build
```

## Parecer formal

`CYCLE1_GREEN_READY_FOR_CYCLE2` (substituído pelo parecer da R1, abaixo)


---

## R1 — Correções pós-revisão independente

| Campo | Valor |
|---|---|
| Data | 2026-10-27 |
| Branch | `hfi/c1c0e80e-b0b6-4f1f-965c-767ddb70f975/oak` |
| Worktree | `/home/ciro/.cache/claude-hfi/-home-ciro-dev-prog-guildbox-refactor-0002-0009/oak` |
| Base | `05e1705` (HEAD do handoff do Ciclo 1, igual a `feat/refactor-0002-0009`) |
| HEAD final | commit "docs: handoff R1" (anterior: `6c2a984`; ver `git log`) |

**Worktree.** O pedido indicava `/home/ciro/dev/prog/guildbox-refactor-0002-0009`.
Como no Ciclo 1, o ambiente de execução proíbe sair da worktree isolada. Esta
partiu do mesmo commit `05e1705`, com a árvore limpa. `feat/refactor-0002-0009`
não foi tocada; para levar a R1 até ela, basta um fast-forward
(`git merge --ff-only hfi/c1c0e80e-b0b6-4f1f-965c-767ddb70f975/oak`).

**Pré-checagem.** As 4 migrations do ciclo, o código de 0002/0003/0004/0007 e
este handoff estavam presentes. Não houve safety stop.

### Findings corrigidos

| Finding | Causa raiz | Correção | Commit |
|---|---|---|---|
| R1-F1 publicação atômica | `publish_onboarding_run` travava o run com `FOR UPDATE`, mas comitava logo depois de gravar o preview. Os helpers (`create_*`/`update_*`, `merge_profile`, `get_or_create_profile`, `_record_publication`, `ensure_primary_base`) também comitavam. Cada commit soltava o lock: outra requisição via o run ainda `draft` e publicava de novo, e uma falha no meio deixava publicação parcial. | `atomic(db)` e `commit_or_flush(db)` em `app/core/database.py`. Dentro da fronteira, os helpers fazem `flush()`, e o único commit fica no fim, com o run já `published`. Exceção faz rollback de tudo. `ensure_primary_base` passa a tratar o conflito de criação num savepoint (`begin_nested`), sem desfazer a transação de quem chamou. Fora da fronteira, todos os helpers continuam comitando como antes. | `74aecd0` |
| R1-F2 `content_version` sem lost update | `bump_index_version` fazia `content_version += 1` sobre o objeto em memória. O Perfil lia a principal sem lock. Além disso, `with_for_update()` sem `populate_existing` não atualiza um objeto que já está no mapa de identidade da sessão. Duas mudanças partiam de N e gravavam N+1, e o job podia marcar `ready` sem a segunda mudança. | Incremento feito no banco: `UPDATE knowledge_bases SET content_version = content_version + 1 ... RETURNING`, com o valor devolvido gravado no objeto (`set_committed_value`). O UPDATE trava a linha até o commit. Não há mecanismo novo: o debounce e o requeue da 0007 seguem iguais. | `67d1490` |
| R1-F3 principal nunca arquivada | `update()` checava o arquivamento com o `is_primary` **atual**. `{is_primary: true, status: archived}` numa Base ativa e não principal passava e terminava principal + arquivada. | O estado final pretendido é validado: arquivar com `is_primary=true` no mesmo PATCH dá 409 ("A Base principal não pode ser arquivada."). A regra e a mensagem de arquivar a principal atual não mudaram. | `09d83d0` |
| R1-H1 migrations históricas | `b091276` ("ruff limpo") removeu uma linha em branco de três revisions anteriores ao ciclo. | As três foram restauradas byte a byte a partir de `7c7212b` (`git diff 7c7212b -- <arquivos>` vazio). Para manter o ruff limpo sem tocá-las, o `I001` é ignorado **só nesses três arquivos** (`[tool.ruff.lint.per-file-ignores]` no `pyproject.toml`). | `0825ca6` |
| R1-H2 EOF | linha em branco extra no fim de `agentForm.ts` | removida | `6c2a984` |

### Testes RED → GREEN

| Teste | RED observado | GREEN |
|---|---|---|
| `test_knowledge_onboarding_api.py::test_concurrent_publish_of_same_run_publishes_once` (2 threads/sessões; a 1ª pausa no meio da publicação; Company B publicada antes como controle) | "a segunda publicação não esperou o lock do run" | a 2ª espera o lock e recebe `KnowledgeOnboardingConflictError`; 1 política, 1 FAQ, 1 serviço, 3 publicações, 1 Base; run `published`; Company B intacta |
| `…::test_publish_failure_midway_rolls_back_everything` (falha simulada no catálogo) | política e FAQ ficavam gravadas | nada fica gravado: sem conteúdo, rastreio ou Base, Perfil igual, run `draft` sem `published_base_id`; nova tentativa publica 3 itens |
| `test_structured_index_job.py::test_concurrent_profile_and_faq_changes_both_advance_version` | `assert 2 == 1 + 2` | versão final N+2; Base de outra Company intacta |
| `…::test_job_does_not_end_ready_when_concurrent_change_lands_during_embedding` | `assert 2 == 2 + 1` (job terminava `ready`) | versão avança, `structured_index_version` = versão lida no início, status `queued`, novo job enviado |
| `test_knowledge_bases.py::test_patch_primary_and_archived_together_is_rejected` | `assert 200 == 409` | 409 para ativa não principal e para a principal; 404 para Base de outra Company; estados intactos nas duas Companies |
| `…::test_moving_primary_to_another_active_base_keeps_tenants_apart` | passou já no RED (comportamento existente, entra como guarda) | mover a principal para outra ativa: 200; principal da outra Company intacta |

Nenhum `skip`/`xfail`, nenhuma asserção removida ou relaxada.

### Autocorreções

| Problema | Causa | Correção |
|---|---|---|
| Os testes de F2 passaram de primeira | 1) `get_or_create_profile` comitava antes do bump e expirava o objeto velho; 2) o mapa de identidade guarda referências fracas e o objeto lido era coletado | o teste cria o Perfil antes e mantém uma referência forte ao objeto lido (como uma requisição real). Depois disso, RED confirmado |
| Durante a R1, um `str.replace` meu inseriu uma linha no teste existente `test_profile_update_requests_primary_reindex_only_on_change` e ele falhou | erro de edição, não do código | linha revertida antes do commit. O teste ficou idêntico ao original e verde |
| Restaurar as migrations trouxe de volta 3 avisos `I001` no ruff | as revisions eram o motivo do "ruff limpo" | `per-file-ignores` só nesses arquivos, em vez de mexer neles |

### Desvios e observações

- **Bancos do ambiente.** `guildbox_oak` e `guildbox_oak_test` (os do `.env`
  desta worktree) estavam carimbados com `0007a1b2c3d4`, revisão de uma execução
  irmã anterior que não existe nesta branch. Com eles, `test_migration_0003/0004`
  falham com `Can't locate revision` (510 passed / 2 failed na primeira rodada
  completa). Isso é estado do ambiente, não do código. Os bancos antigos **não
  foram apagados nem alterados**. Criei `guildbox_oak_r1` e
  `guildbox_oak_r1_test` (com `vector` e `btree_gist`), subi os dois até o head
  e rodei os gates com `DATABASE_URL`/`DATABASE_URL_TEST` apontando para eles
  por variável de ambiente (`.env` sem mudança).
- **Fora do escopo, sem mudança:** `app/documents/{service,processing}.py`
  também fazem `content_version += 1`, mas são anteriores ao ciclo e travam a
  Base com `FOR UPDATE` antes, recém-lida na mesma requisição. Ficam como
  ponto de atenção: se um dia passarem a reusar um objeto já carregado, devem
  usar `bump_index_version`.
- `atomic` é usado só na publicação do onboarding. Não houve refatoração geral
  das transações dos services.

### Arquivos alterados

`backend/app/core/database.py`, `backend/app/knowledge/service.py`,
`backend/app/knowledge/structured_indexing.py`, `backend/app/companies/profile.py`,
`backend/pyproject.toml`, `backend/tests/test_knowledge_onboarding_api.py`,
`backend/tests/test_structured_index_job.py`, `backend/tests/test_knowledge_bases.py`,
as 3 migrations históricas (restauradas), `frontend/src/features/agents/agentForm.ts`,
este handoff.

### Gates

| Gate | Resultado |
|---|---|
| Regressão focada F1 (onboarding API/serviço, Bases, políticas, Perfil, catálogo, Agents, sugestões, índice/job, prontidão) | 154 passed |
| Regressão focada F2 (+ documentos, retrieval vetorial) | 136 passed |
| Regressão focada F3 (`test_knowledge_bases.py`) | 18 passed |
| `ruff check .` | All checks passed! |
| `pytest -q` (bancos `guildbox_oak_r1*`) | **512 passed**, 0 failed, 279,8 s (inclui `test_migration_0003/0004`, `test_schema_0003/0004/0007`, isolamento multi-tenant) |
| `pytest -q` (bancos `guildbox_oak*` antigos) | 510 passed / 2 failed: só as migrations, por revisão desconhecida no banco (ver Desvios) |
| `alembic check` | No new upgrade operations detected; `alembic heads` = `ba8b08f2edcc (head)` |
| `npm run lint` | saída 0; 0 erros, 2 avisos pré-existentes (react-refresh) |
| `npm test -- --run` | 20 arquivos, **77 passed** |
| `npm run build` | `✓ built` |
| `git diff --check` (e `git diff --check 7c7212b`) | sem findings |

### Restrições

- [x] NO CICLO 2: nada de 0005/0006/0008/0009.
- [x] NO MERGE em `main`, NO PUSH, NO DEPLOY, NO produção.
- [x] Sem rebase. Histórico linear sobre `05e1705`.
- [x] Nenhuma migration histórica alterada: as três restauradas são idênticas a `7c7212b`. As do ciclo não foram tocadas.

### Parecer formal da R1

`CYCLE1_R1_GREEN_READY_FOR_CANONICAL_INTEGRATION_AND_CYCLE2`
