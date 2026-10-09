# 0004 — Onboarding dividido: Empresa e Funcionário

| Campo | Valor |
|---|---|
| Status | aprovada |
| Branch | `feat/0004-onboarding-dividido` |
| Item do ROADMAP | K4 itens 8–10; [0001](../0001-conhecimento-rag-roteamento/SPEC.md) §4.2 |
| Criada em | 2026-10-09 |
| Aprovada em | 2026-10-09 |

Depende de: [0003](../0003-perfil-empresa-destinos/SPEC.md) concluída.

## Problema

Depois da 0003 o backend sabe separar destinos, mas a experiência ainda é a
antiga: o onboarding mora na sexta aba de uma Base que o usuário precisa
criar antes, mistura perguntas da empresa com perguntas de comportamento, e
o formulário do Funcionário pede tom e regras em texto livre sem aproveitar
nada do que foi respondido. Não existe "primeira vez" guiada.

## Objetivo

Dois fluxos guiados com o mesmo motor de template/run/preview/publicação:
**Onboarding da Empresa**, acessível fora de qualquer Base e que cria a Base
principal sozinho, e **Onboarding do Funcionário**, embutido na criação e
edição do Agent, com sugestões derivadas do Perfil.

## Fora de escopo

- checklist de prontidão na Home e reindexação automática (0007);
- edição item a item do preview com diff contra a Base (fica como
  pendência K4 item 10, candidata futura);
- mudanças no prompt (0005).

## Comportamento esperado

### 1. Runs de onboarding no escopo da Company

- `knowledge_onboarding_runs.knowledge_base_id` passa a ser **nullable**. Um
  run criado pelas rotas novas nasce sem Base; na publicação, a Base alvo é
  `ensure_primary_base(company)`.
- Rotas novas (mesmas permissões das atuais):

| Método e endpoint | Permissão | Uso |
|---|---|---|
| `POST /knowledge/onboarding-runs` | Owner | cria rascunho da Company (`template_code`, `template_version=2`, `answers`) |
| `GET /knowledge/onboarding-runs` | autenticado | lista runs da Company (inclui os antigos com Base) |
| `GET /knowledge/onboarding-runs/{run_id}` | autenticado | consulta |
| `PATCH /knowledge/onboarding-runs/{run_id}` | Owner | substitui respostas e recalcula preview |
| `POST /knowledge/onboarding-runs/{run_id}/preview` | Owner | recalcula preview |
| `POST /knowledge/onboarding-runs/{run_id}/publish` | Owner | publica no Perfil e na Base principal |
| `POST /knowledge/onboarding-runs/{run_id}/revisions` | Owner | cria novo rascunho a partir de um run publicado (substitui a cópia feita hoje no frontend) |

- As rotas `/knowledge/bases/{id}/onboarding-runs*` são **removidas**. Runs
  antigos continuam visíveis pela listagem da Company, com `knowledge_base_id`
  preenchido.
- Regra de unicidade: no máximo **um run em rascunho por Company** (índice
  único parcial `uq_onboarding_runs_one_draft_per_company (company_id) WHERE
  status IN ('draft','ready_to_publish')`). `POST` com rascunho existente
  responde 409 com `detail = {"message": "...", "draft_run_id": "<uuid>"}`.
  A migration, **antes** de criar o índice, arquiva (`status='archived'`)
  todos os rascunhos legados de cada Company exceto o mais recente por
  `updated_at`.
- `KnowledgeOnboardingRunOut` ganha `knowledge_base_id: uuid | null`,
  `published_base_id` (Base onde foi publicado) e `agent_behavior_pending`.

### 2. Tela "Onboarding da Empresa" (`/app/conhecimento/onboarding`)

- Nova página, link primário em `/app/conhecimento` ("Contar sobre a
  empresa") e atalho na Home (0007 refina).
- Renderiza somente seções com `scope=company` do template v2, em passos
  (uma seção por passo, navegação anterior/próximo, indicador de progresso,
  salvamento automático de rascunho ao trocar de passo via `PATCH`).
- Passo final "Revisão" mostra o preview em quatro blocos: **Perfil da
  empresa** (campo a campo, com "vazio" destacado), **Políticas**, **FAQ**,
  **Catálogo**; alerta de lacunas (`skipped`) e `completion_score` com a
  faixa textual do documento de produto (incompleto / utilizável / bom /
  pronto).
- Publicar chama `publish` e, em sucesso, redireciona para
  `/app/conhecimento/{base_principal}` com mensagem "Perfil e conhecimento
  publicados na Base principal".
- Quando já existe run publicado e nenhum rascunho, a página abre em modo
  leitura com "Criar nova revisão" (chama `/revisions`).
- `KnowledgeOnboardingPanel.tsx` (aba dentro da Base) é **removido**; a aba
  `Onboarding` da Base vira um cartão "O onboarding da empresa fica em
  Conhecimento → Contar sobre a empresa", apenas quando a Base é a principal.

### 3. Tela "Perfil da empresa" (`/app/configuracoes`, seção própria)

Mantém o formulário simples da 0003 para edição direta, com `completion`
visível e link "Refazer onboarding guiado". Edição direta e onboarding
escrevem na mesma entidade; a última gravação vence.

### 4. Onboarding do Funcionário (criação e edição)

- `NewAgentPage` e `AgentDetailPage` passam a ter três etapas no formulário:
  1. **Identidade**: canal, nome, avatar, objetivo, personalidade;
  2. **Comportamento**: perguntas da seção `scope=agent` do template v2,
     renderizadas pelo mesmo componente de perguntas do onboarding da
     empresa (`OnboardingQuestionField`), gravando direto nos campos do
     Agent (`communication_tone`, `emoji_usage`, `disclosure`,
     `handoff_rules`, `forbidden_topics`, `never_promise`) e
     `behavior_rules`;
  3. **Conhecimento e agenda**: Bases associadas (a principal vem marcada e
     não pode ser desmarcada quando é a única), "Ajustes deste funcionário"
     (`profile_extra_context`, `profile_excluded_fields`), agenda semanal,
     fuso, fora do horário, `appointments_enabled`.
- **Sugestões a partir do Perfil** (`GET /agents/suggestions`, autenticado):
  devolve `objective`, `personality`, `disclosure` e `name_examples` gerados
  deterministicamente de templates em pt-BR com os campos do Perfil, sem
  LLM. Ex.: objetivo "Recepcionar clientes da {public_name}, tirar dúvidas
  sobre {main_offers[:3]} e encaminhar para um atendente quando faltar
  informação." Botão "Usar sugestão" por campo. Quando o Perfil está vazio, a
  resposta vem com `available=false` e a UI mostra "Conte sobre a empresa
  primeiro" com link.
- **Aproveitar respostas do onboarding**: se o último run publicado tiver
  `agent_behavior_pending=true`, a etapa 2 abre pré-preenchida com essas
  respostas e um aviso "Preenchido a partir do onboarding da empresa". O
  formulário envia `apply_onboarding_run_id=<run.id>` em `POST /agents` ou
  `PATCH /agents/{id}` (campo opcional, não persistido no Agent). Só então o
  backend marca o run com `agent_behavior_applied_at`, e
  `agent_behavior_pending` passa a `false`. Salvar o Agent sem esse campo
  não altera a pendência. Run inexistente ou de outra Company → 404.
- **Associação padrão**: `create_agent` associa `ensure_primary_base` quando
  o payload não traz `knowledge_base_ids`; `AgentCreate` ganha
  `knowledge_base_ids: list[uuid] | None`. Isso elimina o passo manual de
  associar depois de criar. Efeito colateral declarado: criar um Agent em
  Company sem Base cria a Base principal (complementa a D5 da 0001, que
  previa a criação só na publicação do onboarding).
- O texto "As Bases poderão ser criadas na F4" e similares são removidos.

### 5. Componentes compartilhados

- `features/onboarding/OnboardingQuestionField.tsx`: renderiza um
  `OnboardingQuestionDefinition` por tipo (`short_text`, `long_text`, `list`,
  `single_select`, `catalog_list`, `faq_list`) com `help_text`, placeholder,
  obrigatório e erro.
- `features/onboarding/useOnboardingRun.ts`: carrega template, run atual,
  salva rascunho, preview, publica, cria revisão.
- `features/onboarding/OnboardingPreview.tsx`: blocos de preview.

## Critérios de aceite

- **CA-1** `POST /knowledge/onboarding-runs` cria run sem Base; segundo
  `POST` com rascunho aberto responde 409 com `detail.draft_run_id`.
- **CA-1b** Migration: Company com dois rascunhos legados termina com só o
  mais recente em `draft` e o outro `archived`; o índice único existe
  (teste de migration com seed SQL, padrão da 0003 CA-12).
- **CA-2** `publish` em Company sem Base cria "Conhecimento principal",
  marca `is_primary`, publica Perfil e itens nela e devolve
  `published_base_id`.
- **CA-3** `publish` em Company com Base principal existente usa essa Base;
  não cria outra.
- **CA-4** `POST /revisions` em run publicado cria rascunho com as mesmas
  `answers`; em run não publicado responde 409.
- **CA-5** Rotas antigas `/knowledge/bases/{id}/onboarding-runs` não existem
  (404) e runs antigos aparecem em `GET /knowledge/onboarding-runs` com
  `knowledge_base_id` preenchido.
- **CA-6** `GET /agents/suggestions` devolve textos contendo `public_name` e
  as três primeiras `main_offers`; com Perfil vazio devolve
  `available=false`.
- **CA-7** `POST /agents` sem `knowledge_base_ids` associa a Base principal;
  com lista explícita respeita a lista; com Base de outra Company responde
  404.
- **CA-8** `POST`/`PATCH /agents` com `apply_onboarding_run_id` de um run
  publicado grava `agent_behavior_applied_at` e a listagem passa a mostrar
  `agent_behavior_pending=false`; sem o campo, a pendência não muda; run de
  outra Company → 404.
- **CA-9** Frontend: página `/app/conhecimento/onboarding` renderiza só
  seções `scope=company` (teste de componente com template fixture
  contendo uma seção `agent`); `NewAgentPage` renderiza as perguntas
  `scope=agent` na etapa 2 (teste de componente).
- **CA-10** Frontend: `useOnboardingRun` salva rascunho ao avançar de passo
  (teste com `fetch` mockado verificando `PATCH`).
- **CA-11** `KnowledgeOnboardingPanel.tsx` removido; `npm run lint`,
  `npm test -- --run`, `npm run build` verdes.
- **CA-12** Docs: `API.md` §7 reescrito para runs da Company e `/revisions`;
  `KNOWLEDGE_ONBOARDING_AND_RAG.md` seção K4 atualizada; `STATE.md`.

## Impacto

| Área | Mudança |
|---|---|
| Módulos | `knowledge` (runs da Company, revisions, primary), `agents` (suggestions, knowledge_base_ids na criação, applied_at), frontend (3 páginas, 3 componentes novos, 1 removido) |
| Tabelas e migration | `knowledge_onboarding_runs.knowledge_base_id` nullable; `published_base_id` UUID nullable; `agent_behavior_applied_at` timestamptz nullable; índice único parcial de rascunho por Company |
| Variáveis de ambiente | nenhuma |
| API | rotas de onboarding movidas; `GET /agents/suggestions`; `AgentCreate.knowledge_base_ids`; `apply_onboarding_run_id` em `POST`/`PATCH /agents` |
| Frontend | `OnboardingCompanyPage`, `OnboardingQuestionField`, `OnboardingPreview`, `useOnboardingRun`, `NewAgentPage`/`AgentDetailPage` em etapas, rota nova em `App.tsx` |
| Workers e scripts | nenhum |

## Decisões tomadas

- Um único template com `scope` por seção em vez de dois templates: evita
  duplicar validação e mantém `code` estável entre empresa e agente.
- Sugestões determinísticas, sem LLM: previsíveis, baratas e testáveis; uma
  versão com modelo pode vir depois sem mudar o contrato.
- Run de rascunho único por Company: simplifica a UI ("o rascunho") e evita
  publicações concorrentes.

## Riscos e pontos em aberto

- A migração dos runs antigos para o escopo da Company é só de leitura
  (coluna nullable); nenhum run antigo é republicável.
- O formulário do Agent em etapas é a maior mudança visual do ciclo; se o
  PLANO indicar, a etapa 3 pode reaproveitar os componentes atuais sem
  redesenho.
