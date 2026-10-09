# 0007 — Pipeline do novato: prontidão, reindexação automática e Home

| Campo | Valor |
|---|---|
| Status | aprovada |
| Branch | `feat/0007-pipeline-novato` |
| Item do ROADMAP | K4 item 9; "Fechar MVP operacional"; [0001](../0001-conhecimento-rag-roteamento/SPEC.md) §4.3 |
| Criada em | 2026-10-09 |
| Aprovada em | 2026-10-09 |

Depende de: [0004](../0004-onboarding-dividido/SPEC.md) concluída.
Independente de 0005 e 0006.

## Problema

Nada diz ao Owner novo o que fazer e em que ordem. A Home mostra cartões
"Próximos módulos" com rótulos internos F3/F4/F5 (`DashboardPage.tsx:350`),
o detalhe do Agent fala em "F4" (`AgentDetailPage.tsx:308`), a reindexação
semântica é um botão que o usuário precisa lembrar de apertar depois de cada
edição, e ativar um Agent não mostra o que falta.

## Objetivo

Um checklist de prontidão calculado no backend, exibido na Home e no Agent,
com atalhos para cada passo; reindexação semântica automática por job
depois de qualquer publicação ou edição; textos internos removidos.

## Fora de escopo

- bloquear ativação por completude (regra do MVP: orientar, não bloquear);
- notificações por e-mail;
- métricas de uso do checklist.

## Comportamento esperado

### 1. `GET /companies/me/readiness` (autenticado)

```json
{
  "score": 0-100,
  "level": "incomplete" | "testable" | "assisted" | "ready",
  "steps": [
    {"code": "channel_connected", "status": "done" | "pending" | "attention",
     "title": "Conectar um canal", "detail": "Instagram @loja conectado",
     "href": "/app/canais"},
    {"code": "company_profile", "status": "pending",
     "title": "Contar sobre a empresa", "detail": "Perfil 40% preenchido: faltam endereço e horário",
     "href": "/app/conhecimento/onboarding"},
    {"code": "offers", "status": "done", "title": "Cadastrar o que você oferece", "detail": "6 serviços, 2 produtos", "href": "/app/conhecimento/{base_principal}"},
    {"code": "agent_created", "status": "pending", "title": "Criar o Funcionário", "detail": "Nenhum Funcionário com Base associada", "href": "/app/funcionarios/novo"},
    {"code": "playground_tested", "status": "pending", "title": "Testar no Playground", "detail": "Nenhum teste ainda", "href": "/app/funcionarios/{agent}/playground"},
    {"code": "agent_active", "status": "pending", "title": "Ativar", "detail": "…", "href": "/app/funcionarios/{agent}"},
    {"code": "knowledge_indexed", "status": "attention", "title": "Conhecimento atualizado", "detail": "Base principal reindexando…", "href": null}
  ],
  "next_step_code": "company_profile"
}
```

Regras de cada passo (`companies/readiness.py`):

| Passo | `done` quando | `attention` quando |
|---|---|---|
| `channel_connected` | existe Channel com `connection_status=connected` e `is_active` | conectado mas inativo |
| `company_profile` | `profile_completion ≥ 70` | 1–69 |
| `offers` | ≥ 1 item ativo de catálogo em Base ativa **ou** `main_offers` não vazio | — |
| `agent_created` | ≥ 1 Agent com ≥ 1 Base ativa associada | Agent sem Base |
| `playground_tested` | ≥ 1 `ai_usage_records` com `origin=playground` da Company | — |
| `agent_active` | ≥ 1 Agent `active` em Channel conectado | Agent ativo em Channel não conectado |
| `knowledge_indexed` | todas as Bases ativas com `structured_index_status=ready` e versão igual a `content_version` | alguma `pending`/`queued`/`indexing` (`failed` → `pending` do passo) |

`score` = soma dos pesos dos passos `done`: canal 15, perfil 25, ofertas
15, agente 15, playground 10, ativo 15, indexado 5. `level`: 0–39
`incomplete`, 40–69 `testable`, 70–89 `assisted`, 90–100 `ready`.
`next_step_code` é o primeiro não-`done` na ordem da tabela.

### 2. Reindexação automática

- `structured_index_status` ganha os valores `queued` e `indexing`.
- `knowledge/service._bump_content_version` passa a receber `db` e a chamar
  `structured_indexing.request_reindex(db, knowledge_base)`, que marca a Base
  `queued` e **acumula** `knowledge_base.id` em `db.info["reindex_base_ids"]`
  (conjunto). O envio ao Dramatiq acontece **uma vez por requisição**, em
  `core/database.py::get_db`, depois do `yield`: se a sessão terminou sem
  exceção e o conjunto não está vazio, chama
  `structured_indexing.enqueue_pending_reindex(db)`, que envia
  `index_structured_knowledge_base.send(str(base_id))` para cada id distinto
  e limpa o conjunto. Scripts e workers que usam `SessionLocal` diretamente
  chamam `enqueue_pending_reindex` explicitamente quando precisarem.
  Alterações do Perfil (`update_profile`) pedem reindexação da Base principal
  pelo mesmo mecanismo.
- Actor novo em `workers/tasks.py`:
  `index_structured_knowledge_base(knowledge_base_id: str)` com
  `max_retries=0, time_limit=600_000`, chamando
  `structured_indexing.index_structured_knowledge_base_by_id(uuid)`, que:
  - lê a Base com `FOR UPDATE`; se o status não for `queued` ou a versão já
    estiver indexada, retorna sem trabalho (debounce natural de múltiplos
    envios);
  - marca `indexing`, solta o lock, gera embeddings e grava como hoje;
  - em sucesso marca `ready` com `structured_index_version=content_version`
    lido **no início**; se durante a indexação `content_version` avançou, o
    status final volta para `queued` e um novo job é enviado;
  - em falha marca `failed` com `structured_index_error` (coluna nova Text).
- `STRUCTURED_INDEX_AUTO_ENABLED` (bool, default `true`) permite desligar em
  ambientes sem worker; com `false`, o comportamento é o atual (`pending` +
  botão). **Nos testes** a flag é fixada em `false` em `tests/conftest.py`
  (estendendo o bloco de ambiente da 0002), para que a suíte não dependa de
  Redis; os testes de CA-5, CA-6, CA-8 e CA-9 ligam a flag com `monkeypatch`
  e substituem `index_structured_knowledge_base.send` por um fake.
- `POST /knowledge/bases/{id}/structured-index` continua existindo e passa a
  **enfileirar** (202 Accepted com `{"status": "queued"}`) em vez de rodar
  síncrono quando a flag está ligada; síncrono quando desligada.
- UI: o alerta "Esta Base mudou e precisa reindexar" vira indicador discreto
  "Atualizando conhecimento…" (`queued`/`indexing`) e some em `ready`; em
  `failed` mostra o erro e o botão "Tentar novamente"; o botão "Reindexar
  agora" migra para a seção de configurações avançadas da Base.
- `scripts/index_structured_knowledge.py` continua para operação local.

### 3. Home

- Remover a seção "Próximos módulos" e o texto "enquanto configuramos os
  próximos módulos".
- Nova seção "Primeiros passos" no topo quando `level != ready`: lista os
  `steps` com ícone de status, `detail` e botão para `href`; o
  `next_step_code` vem destacado. Quando `ready`, a seção vira uma linha
  compacta "Operação pronta · 100%" com link para rever.
- `loadDashboard` passa a chamar `/companies/me/readiness`.

### 4. Detalhe do Agent

- Substituir o texto "As Bases poderão ser criadas na F4" por estado vazio
  real com botão "Criar Base principal" (chama `ensure_primary_base` via
  `POST /knowledge/bases/primary`, Owner, idempotente, 200) e seleciona.
- Antes de **Ativar**: se `readiness.level` for `incomplete` ou `testable`,
  abrir `ConfirmDialog` com os passos pendentes relevantes
  (`company_profile`, `offers`, `playground_tested`, `knowledge_indexed`) e
  texto "Você pode ativar mesmo assim." Não bloqueia.
- `NewAgentPage`: mensagem de sucesso aponta para o próximo passo do
  checklist em vez do texto fixo atual.

### 5. Página de Conhecimento

- `/app/conhecimento`: cartão "Contar sobre a empresa" com
  `profile_completion` e botão; lista de Bases com selo "Principal".
- Dentro da Base principal, a ordem das abas passa a `Políticas, FAQ,
  Serviços, Produtos, Documentos` (aba Onboarding removida em 0004).

## Critérios de aceite

- **CA-1** Company nova: `readiness.score=0`, `level=incomplete`, todos os
  passos `pending`, `next_step_code=channel_connected`.
- **CA-2** Cenário completo semeado (canal conectado+ativo, Perfil ≥ 70,
  catálogo, Agent com Base, 1 registro de playground, Agent ativo, Base
  `ready` na versão atual) → `score=100`, `level=ready`.
- **CA-3** Agent ativo em Channel desconectado → passo `agent_active` em
  `attention`; Base `pending` → `knowledge_indexed` em `attention`; Perfil
  50% → `company_profile` em `attention` com `detail` listando campos
  faltantes.
- **CA-4** Operator também lê `readiness` (200); outra Company não influencia
  o cálculo (teste com duas Companies).
- **CA-5** Com a flag ligada: criar uma FAQ deixa a Base `queued` e envia
  exatamente um job (`send` fake); publicar um run de onboarding com três
  FAQs e dois serviços (cinco commits internos) envia exatamente **um** job
  para a Base principal; requisição que falha com exceção não envia nada.
- **CA-6** `index_structured_knowledge_base_by_id` com Base `queued` → `ready`
  e versão correta; com Base `ready` já na versão → retorna sem embedar
  (provider fake conta 0 chamadas); versão avançada durante a indexação →
  termina `queued` e reenvia.
- **CA-7** Falha do provedor → `failed` com `structured_index_error`
  preenchido.
- **CA-8** `POST /structured-index` responde 202 `queued` com flag ligada e
  200 com resultado com flag desligada.
- **CA-9** `update_profile` com mudança efetiva pede reindexação da Base
  principal; sem mudança não pede.
- **CA-10** `POST /knowledge/bases/primary` cria ou devolve a principal
  (idempotente) e exige Owner.
- **CA-11** Frontend: Home renderiza "Primeiros passos" com o passo
  destacado a partir de `readiness` mockado; não contém "F3", "F4" nem
  "F5" (teste de componente com `queryByText`).
- **CA-12** Frontend: diálogo de confirmação antes de ativar quando
  `level=testable`; ativação segue após confirmar (teste de componente).
- **CA-13** `npm run lint`, `npm test -- --run`, `npm run build` verdes;
  `ruff`, `pytest`, `alembic check` verdes.
- **CA-14** Docs: `API.md` (readiness, primary, 202 do structured-index),
  `MAPA.md` (worker novo), `KNOWLEDGE.md` (reindexação automática),
  `.env.example`, `STATE.md`.

## Impacto

| Área | Mudança |
|---|---|
| Módulos | `companies/readiness.py` novo + rota; `knowledge/service.py` (`_bump_content_version(db, base)`), `knowledge/structured_indexing.py`, `knowledge/router.py`; `core/database.py` (`get_db` envia jobs pendentes); `workers/tasks.py`; `tests/conftest.py`; frontend Home, Agent, Conhecimento, Base |
| Tabelas e migration | `knowledge_bases.structured_index_error` Text nullable; valores novos de `structured_index_status` (string, sem constraint) |
| Variáveis de ambiente | `STRUCTURED_INDEX_AUTO_ENABLED=true` |
| API | `GET /companies/me/readiness`; `POST /knowledge/bases/primary`; `POST /knowledge/bases/{id}/structured-index` → 202 |
| Frontend | `DashboardPage`, `AgentDetailPage`, `NewAgentPage`, `KnowledgeBasesPage`, `KnowledgeBasePage`, `api/dashboard.ts`, `api/companies.ts` |
| Workers e scripts | actor `index_structured_knowledge_base` |

## Decisões tomadas

- Prontidão calculada no backend: uma fonte da verdade para Home, Agent e
  futuras notificações.
- Reindexação por job com debounce por versão em vez de síncrona na
  requisição: evita latência na edição e múltiplas indexações por rajada.
- Não bloquear ativação: regra registrada em `PRODUCT.md` para o MVP.

## Riscos e pontos em aberto

- Ambiente local sem worker rodando deixa Bases em `queued`; a flag e o
  indicador na UI tornam isso visível. `make local-up` já sobe o worker.
- O envio em `get_db` cobre todas as rotas HTTP; caminhos fora de request
  (scripts) precisam chamar `enqueue_pending_reindex` ou continuar usando o
  comando síncrono. Registrar em `TECNICO.md`.
