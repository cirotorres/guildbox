# 0003 — Perfil da Empresa, políticas e comportamento do Agent (destinos reais)

| Campo | Valor |
|---|---|
| Status | aprovada |
| Branch | `feat/0003-perfil-empresa-destinos` |
| Item do ROADMAP | K1 item 2, K3 item 5, K4 item 8; [0001](../0001-conhecimento-rag-roteamento/SPEC.md) §4.1 |
| Criada em | 2026-10-09 |
| Aprovada em | 2026-10-09 |

Depende de: [0002](../0002-baseline-verde/SPEC.md) concluída.

## Problema

O onboarding grava tudo em uma Base de Conhecimento:

- fatos institucionais (nome, segmento, endereço, horário, pagamento) viram
  FAQs sintéticas em `knowledge/onboarding.py::build_onboarding_preview`;
- comportamento do assistente (tom, emojis, identificação, handoff, assuntos
  proibidos, nunca prometer) vira `CompanyRule` (mesma função), é embedado
  (`structured_indexing.py::_drafts_for_base`) e descartado na busca
  (`retrieval.py::_search_structured_embeddings`, filtro de `COMPANY_RULE`);
- `business.not_served` vira instrução interna quando é um fato dizível ao
  cliente;
- `business.official_contacts` é coletado e nunca lido;
- o campo `destinations` do template JSON é só descritivo: nenhum código o lê
  (`onboarding_templates.py`).

O Agent já possui `objective`, `personality`, `communication_tone` e
`behavior_rules`, então o mesmo tom é digitado em dois lugares e pode
divergir. Regras de comportamento viajam para qualquer Agent que use a Base.

## Objetivo

Separar o que é coletado em três destinos com entidades próprias (Perfil da
Empresa, Políticas visíveis ao cliente, Comportamento do Agent), fazer o
template governar os destinos de fato, e migrar os dados existentes sem perda.

## Fora de escopo

- nova interface do onboarding dividido (0004); nesta spec a UI muda só o
  mínimo para não quebrar: aba `Regras` vira `Políticas`, formulário do Agent
  ganha os campos novos em texto simples;
- mudanças no prompt além de manter o comportamento atual (0005);
- consulta estruturada de catálogo (0006);
- checklist de prontidão e reindexação automática (0007);
- múltiplas unidades/Perfis por Company.

## Comportamento esperado

### 1. Perfil da Empresa (`company_profiles`)

Entidade 1:1 com `companies`. Criada vazia na primeira leitura
(`GET /companies/me/profile`) ou na primeira publicação do onboarding.

| Coluna | Tipo | Observação |
|---|---|---|
| `company_id` | UUID PK/FK companies | 1:1 |
| `public_name` | String(120) nullable | |
| `segment` | String(120) nullable | |
| `short_description` | Text nullable | máx. 800 na API |
| `main_offers` | JSONB list[str] | máx. 20 |
| `differentiators` | JSONB list[str] | máx. 20 |
| `not_served` | JSONB list[str] | fatos negativos; máx. 30 |
| `address` | Text nullable | máx. 600 |
| `reference_point` | String(200) nullable | |
| `service_hours` | Text nullable | máx. 600 |
| `holidays` | Text nullable | máx. 600 |
| `payment_methods` | JSONB list[str] | máx. 20 |
| `parking_or_access` | Text nullable | máx. 800 |
| `official_contacts` | JSONB list[str] | máx. 20 |
| `content_version` | Integer default 1 | incrementa a cada alteração efetiva |
| `created_at`, `updated_at` | | `TimestampMixin` |

Serviço `companies/profile.py`:

- `get_or_create_profile(db, company) -> CompanyProfile`;
- `update_profile(db, company, data: CompanyProfileUpdate) -> CompanyProfile`
  (PUT completo; campos omitidos viram nulos/lista vazia; no-op não
  incrementa `content_version`);
- `profile_completion(profile) -> int` de 0 a 100, com pesos:
  `public_name` 15, `segment` 10, `short_description` 15, `main_offers` 15,
  `address` 10, `service_hours` 15, `payment_methods` 10,
  `official_contacts` 5, `differentiators` 5. Campos opcionais restantes não
  pontuam.
- `render_profile_text(profile) -> str`: texto em pt-BR, uma linha por campo
  preenchido, usado pela indexação semântica e, em 0005, pela "Ficha da
  Empresa".

Indexação: o Perfil gera fontes em `structured_knowledge_embeddings` com
`kind=company_profile`. A coluna `kind` dessa tabela deixa de ser tipada como
`KnowledgeKind` e passa a usar um enum próprio, `StructuredSourceKind`
(`faq`, `policy`, `product`, `service`, `company_profile`), com mapeamento
explícito para `PlaygroundSourceKind` em `retrieval._structured_source_kind`.
`KnowledgeKind` **não** ganha `company_profile` (o Perfil não é uma linha de
`knowledge`). Como a tabela exige `knowledge_id` e `knowledge_base_id`, o
Perfil é indexado na **Base principal** (§3) com `knowledge_id` nulo: a
coluna `knowledge_id` passa a ser nullable e a PK da tabela passa a ser uma
coluna `id` UUID própria (`gen_random_uuid()`). São geradas no máximo quatro
fontes: `identidade` (nome, segmento, descrição, ofertas, diferenciais, não
atendidos), `localizacao` (endereço, referência, acesso), `atendimento`
(horário, feriados, contatos) e `pagamento`. Fontes vazias não são geradas.

Busca: fontes `company_profile` são consultadas por `company_id` e
`kind=company_profile`, **sem** exigir que o Agent esteja associado à Base
principal (D3: todo Agent da Company recebe o Perfil). As demais fontes
continuam filtradas pela associação Agent ↔ Base.

### 2. Políticas visíveis ao cliente (`kind=policy`)

Novo `KnowledgeKind.POLICY` com tabela filha `customer_policies`:

| Coluna | Tipo |
|---|---|
| `knowledge_id` | UUID PK/FK knowledge |
| `title` | String(255) |
| `content` | Text (máx. 5000) |
| `category` | String(32): `cancellation`, `rescheduling`, `exchange_return`, `warranty`, `delay`, `payment`, `other` |
| `priority` | Integer default 100 (0–1000) |

Rotas (mesmas permissões das FAQs):

| Método e endpoint | Permissão | Uso |
|---|---|---|
| `POST /knowledge/bases/{id}/policies` | Owner | cria política (201) |
| `GET /knowledge/bases/{id}/policies?include_archived=` | autenticado | lista |
| `GET /knowledge/policies/{knowledge_id}` | autenticado | consulta |
| `PATCH /knowledge/policies/{knowledge_id}` | Owner | edita, inclusive `status` |

As rotas `/rules` e `/knowledge/rules/{id}` são **removidas** junto com
`KnowledgeKind.COMPANY_RULE`, a tabela `company_rules`,
`KnowledgeOnboardingPublicationTargetKind.COMPANY_RULE` e
`PlaygroundSourceKind.COMPANY_RULE`. Entra `PlaygroundSourceKind.POLICY` e
`PlaygroundSourceKind.COMPANY_PROFILE`.

Políticas são indexadas em `structured_knowledge_embeddings` com
`kind=policy`. Diferente das regras antigas, elas são **fontes legítimas de
resposta**; nesta spec ainda chegam ao prompt pelo bloco transitório
`rules` (abaixo) e, a partir da 0005, como evidência ranqueada.

Comportamento transitório do prompt (até 0005): `search_structured_knowledge`
continua devolvendo `rules`, agora preenchido com as **políticas** ativas da
Base (título + conteúdo, ordenadas por `priority`), para o bloco "REGRAS
CONFIÁVEIS DA EMPRESA". Enquanto `rules` existir, políticas **não** entram
também em `evidence` (evita duplicar no prompt); a 0005 remove `rules` e
passa políticas para a evidência. Assim o comportamento observável do
Playground não regride nesta spec.

### 3. Base principal

`knowledge_bases.is_primary` Boolean default false, com índice único parcial
`uq_knowledge_bases_primary_per_company (company_id) WHERE is_primary`.

- `knowledge/service.py::ensure_primary_base(db, company) -> KnowledgeBase`:
  devolve a Base principal ativa; se não existir, cria `Conhecimento
  principal` (se o nome já existir, usa `Conhecimento principal (2)`, etc.) e
  marca `is_primary=true`.
- Arquivar a Base principal exige que outra seja marcada antes
  (`PATCH /knowledge/bases/{id}` com `is_primary=true` move a marca).
  Tentativa de arquivar a principal responde 409 `"A Base principal não pode
  ser arquivada. Marque outra Base como principal antes."`.
- `KnowledgeBaseOut` ganha `is_primary`.
- Migração: para cada Company com Bases ativas, a Base ativa mais antiga vira
  principal. Companies sem Base não ganham Base na migração (será criada na
  primeira publicação ou pela 0004).

### 4. Comportamento do Agent

Colunas novas em `agents`:

| Coluna | Tipo | Default |
|---|---|---|
| `emoji_usage` | String(20): `none`, `few`, `moderate` | `few` |
| `disclosure` | Text nullable (máx. 600) | null |
| `handoff_rules` | JSONB list[str] (máx. 30, cada ≤ 300) | `[]` |
| `forbidden_topics` | JSONB list[str] (máx. 30) | `[]` |
| `never_promise` | JSONB list[str] (máx. 30) | `[]` |
| `profile_extra_context` | Text nullable (máx. 1500) | null |
| `profile_excluded_fields` | JSONB list[str] | `[]` |

- `AgentCreate`, `AgentUpdate`, `AgentOut` e `proposed_changes` das change
  requests aceitam os sete campos. `profile_excluded_fields` só aceita nomes
  de campos do Perfil (lista fechada em `companies/profile.py::PROFILE_FIELDS`);
  valor inválido responde 422.
- **Refinamento por Agent é no Agent (D3):** `profile_extra_context` é um
  texto dizível ao cliente que só este Agent conhece (ex.: "atendo somente a
  unidade Aldeota"); `profile_excluded_fields` lista campos do Perfil que
  este Agent **não** deve usar. Nenhum dos dois altera o Perfil. Em 0005 eles
  entram no prompt como "COMPLEMENTO DESTE FUNCIONÁRIO" e como filtro da
  Ficha. Nesta spec, `context_builder` já aplica o filtro de exclusão sobre a
  lista de fontes `company_profile` e anexa `profile_extra_context` ao bloco
  de instruções do Agent, sem outra mudança de layout.
- `context_builder` passa a incluir `emoji_usage`, `disclosure`,
  `handoff_rules`, `forbidden_topics` e `never_promise` no bloco "INSTRUÇÕES
  DE MAIOR PRIORIDADE", em linhas próprias, sem JSON truncado.

### 5. Template com `target` executável

Novo arquivo `onboarding_templates/default_business_v2.json` com
`code: "default_business_v2"` e `version: 2` (o loader atual resolve
`TEMPLATES_DIR/{code}.json`, então o `code` muda junto). `DEFAULT_TEMPLATE_CODE`
e `DEFAULT_TEMPLATE_VERSION` em `onboarding.py` e os defaults de
`KnowledgeOnboardingRunCreate` passam a apontar para o v2. O v1 permanece
carregável para leitura de runs antigos (`GET onboarding-templates/
default_business_v1` continua funcionando), mas `POST onboarding-runs` com
`template_code` diferente de `default_business_v2` ou `template_version`
diferente de 2 responde **422** `"Template de onboarding desatualizado. Use
default_business_v2."` (validação explícita no service, antes de carregar o
template).

Cada pergunta recebe:

```json
"target": {"type": "company_profile", "field": "public_name"}
"target": {"type": "agent", "field": "communication_tone"}
"target": {"type": "knowledge", "kind": "faq"}
"target": {"type": "knowledge", "kind": "policy", "category": "cancellation"}
"target": {"type": "catalog", "kind": "service"}
```

Seções e `scope`:

| Seção | `scope` | Perguntas |
|---|---|---|
| `business_identity` | `company` | `business.public_name`, `business.segment`, `business.short_description`, `business.main_offers`, `business.differentiators`, `business.not_served` |
| `essential_info` | `company` | `business.address`, `business.reference_point`, `business.service_hours`, `business.holidays`, `business.payment_methods`, `business.parking_or_access`, `business.official_contacts` |
| `customer_policies` | `company` | `policy.cancellation`, `policy.rescheduling`, `policy.exchange_return`, `policy.warranty`, `policy.delay`, `policy.other` (todos `long_text`, opcionais, ≤ 1000) |
| `catalog` | `company` | `services`, `products` |
| `guided_faq` | `company` | `faqs` |
| `agent_behavior` | `agent` | `agent.tone` → `communication_tone`; `agent.emoji_usage` → `emoji_usage` (`none|few|moderate`); `agent.disclosure` → `disclosure`; `agent.handoff_rules` → `handoff_rules`; `agent.forbidden_topics` → `forbidden_topics`; `agent.never_promise` → `never_promise` |

`OnboardingQuestionDefinition.target` e `OnboardingSectionDefinition.scope`
são validados pelo Pydantic; `target.field` precisa existir em
`PROFILE_FIELDS` ou nos campos de comportamento do Agent, conforme o tipo.
O teste do template falha se um `target` apontar para campo inexistente.

### 6. Preview e publicação roteados por `target`

`build_onboarding_preview(answers, template)` passa a receber o template e a
produzir:

```json
{
  "completion_score": 0-100,
  "company_profile": {"public_name": "...", "...": "..."},
  "policies": [{"source_code": "policy.cancellation", "title": "Cancelamento", "content": "...", "category": "cancellation"}],
  "faqs": [...],
  "products": [...],
  "services": [...],
  "agent_behavior": {"communication_tone": "...", "emoji_usage": "few", "...": "..."},
  "skipped": ["..."]
}
```

- Não há mais FAQ sintética de identidade, endereço, horário ou pagamento:
  esses dados vão para `company_profile`.
- `rules` desaparece do preview. `KnowledgeOnboardingPreviewOut` perde `rules`
  e ganha `company_profile`, `policies` e `agent_behavior`.
- `completion_score` = `profile_completion(perfil previsto)` × 0,7 + 30 pontos
  distribuídos: ≥1 política 10, ≥1 FAQ 10, ≥1 item de catálogo 10.
- Publicar (`publish_onboarding_run`) com run de `template_version=2`:
  1. grava `company_profile` via `update_profile` (merge: campo ausente na
     resposta **não** apaga valor existente do Perfil; lista vazia também não);
  2. cria/atualiza políticas por `source_code` (mesma trilha de
     `knowledge_onboarding_publications`, `target_kind=policy`);
  3. FAQs, produtos e serviços como hoje;
  4. `agent_behavior` **não é publicado por aqui**: o run guarda as respostas
     em `answers` e a resposta de publicação inclui
     `agent_behavior_pending: true` quando houver respostas nessa seção. Quem
     publica no Agent é o formulário do Agent (0004) ou `PATCH /agents/{id}`.
  5. a Base alvo da publicação continua sendo a Base do run; se a Base do run
     não for a principal, publicar ainda funciona (Perfil é da Company).
- Runs com `template_version=1` publicados continuam legíveis; um run v1 em
  rascunho não pode mais ser publicado (409 `"Template desatualizado. Crie uma
  nova revisão."`), e a UI oferece "Criar nova revisão", que copia respostas
  compatíveis por `code` para um run v2.

### 7. Migração de dados (`company_rule` → políticas e Agent)

Migration única, com os passos na ordem:

1. criar `company_profiles`, `customer_policies`, colunas do Agent,
   `knowledge_bases.is_primary`, alterações em
   `structured_knowledge_embeddings` (coluna `id`, `knowledge_id` nullable);
2. marcar Base principal por Company (§3);
3. para cada `knowledge_onboarding_publications` com `target_kind=company_rule`
   e `source_code in ('agent.tone', 'agent.boundaries')` cujo `target_id`
   ainda aponte para regra ativa:
   - se a Base tiver **exatamente um** Agent associado, copiar para o Agent:
     `agent.tone` → `communication_tone` (valor cru da regra, ex.: "cordial,
     simples e objetivo"); partes "Uso de emojis" → `emoji_usage` por mapa
     (`não usar` → `none`, `poucos` → `few`, `moderada` → `moderate`);
     "Identificação" → `disclosure`; "Chame humano quando:" →
     `handoff_rules`; "Não responda sobre:" → `forbidden_topics`; "Nunca
     prometa:" → `never_promise`; "Não ofereça:" → `not_served` do Perfil;
   - em qualquer caso, arquivar a regra (`knowledge.status=archived`) e
     regravar a publicação correspondente com `target_kind='agent_behavior'`
     (novo valor do enum), `action='archived'` (novo valor) e `target_id`
     nulo, já que o valor `company_rule` deixa de existir no enum;
4. para cada `knowledge` ativo ou arquivado com `kind=company_rule` **não**
   tratado no passo 3: criar `customer_policies` com `title`, `content =
   instruction`, `category=other`, `priority`; `knowledge.kind='policy'`;
5. para FAQs publicadas por onboarding com `source_code in
   ('business.identity', 'business.address', 'business.service_hours',
   'business.payment_methods', 'business.parking_or_access')`: preencher o
   Perfil da Company a partir do run publicado mais recente (`answers`), e
   arquivar essas FAQs (publicação regravada com `target_kind='faq'`,
   `action='archived'`);
6. apagar `structured_knowledge_embeddings` de todas as Bases afetadas e
   marcar `structured_index_status='pending'`;
7. `DROP TABLE company_rules`.

`downgrade()` recria `company_rules` vazia e remove o restante; perda de
dados no downgrade é aceita e documentada no cabeçalho da migration.

### 8. API resultante

| Método e endpoint | Permissão | Uso |
|---|---|---|
| `GET /companies/me/profile` | autenticado | Perfil (cria vazio se não existir) + `completion` |
| `PUT /companies/me/profile` | Owner | substitui o Perfil |
| `POST /knowledge/bases/{id}/policies` | Owner | cria política |
| `GET /knowledge/bases/{id}/policies` | autenticado | lista |
| `GET /knowledge/policies/{knowledge_id}` | autenticado | consulta |
| `PATCH /knowledge/policies/{knowledge_id}` | Owner | edita |
| `PATCH /knowledge/bases/{id}` | Owner | aceita `is_primary: true` |
| `POST /agents`, `PATCH /agents/{id}` | Owner | aceitam campos de comportamento e refinamento |

Removidos: `POST/GET /knowledge/bases/{id}/rules`, `GET/PATCH /knowledge/rules/{id}`.

`CompanyProfileOut`:

```json
{
  "company_id": "uuid",
  "public_name": "Barbearia Vintage",
  "segment": "barbearia",
  "short_description": "...",
  "main_offers": ["Corte", "Barba"],
  "differentiators": [],
  "not_served": ["atendimento domiciliar"],
  "address": "...", "reference_point": null,
  "service_hours": "...", "holidays": null,
  "payment_methods": ["PIX"], "parking_or_access": null,
  "official_contacts": ["WhatsApp (85) 9..."],
  "content_version": 3,
  "completion": 85,
  "updated_at": "..."
}
```

### 9. Frontend mínimo

- aba `Regras` → `Políticas` (`KnowledgeBasePage.tsx`,
  `KnowledgeItemDialog.tsx`): campos título, conteúdo, categoria (select),
  prioridade; API `knowledgeApi.listPolicies/createPolicy/updatePolicy`;
- `AgentForm.tsx`: seção "Comportamento" com `emoji_usage` (select),
  `disclosure` (textarea), `handoff_rules`, `forbidden_topics`,
  `never_promise` (textarea uma por linha) e seção "Ajustes deste
  funcionário" com `profile_extra_context` (textarea) e
  `profile_excluded_fields` (checkboxes dos campos do Perfil, rotulados em
  pt-BR). `agentForm.ts` converte;
- `SettingsPage.tsx`: seção "Perfil da empresa" com os campos do Perfil
  (formulário simples; a versão guiada vem em 0004);
- aba `Onboarding`: lê template v2, renderiza só seções `scope=company`;
  preview mostra "Perfil da empresa", "Políticas", "FAQ", "Serviços",
  "Produtos"; quando `agent_behavior_pending`, mostra aviso "As respostas de
  comportamento serão aplicadas ao criar ou editar um Funcionário".
- Tipos em `api/types.ts` atualizados; `CompanyRule` removido.

## Critérios de aceite

- **CA-1** `GET /companies/me/profile` em Company nova responde 200 com todos
  os campos nulos/vazios, `completion=0` e cria a linha em `company_profiles`.
- **CA-2** `PUT /companies/me/profile` por Owner grava e incrementa
  `content_version`; `PUT` idêntico não incrementa; Operator recebe 403;
  outra Company não enxerga o Perfil.
- **CA-3** `profile_completion` devolve 100 com todos os campos pontuáveis
  preenchidos e 0 vazio; pesos conforme §1 (teste unitário com tabela).
- **CA-4** `POST /knowledge/bases/{id}/policies` cria `knowledge.kind=policy`
  e `customer_policies`; listagem ordena por `priority, title`; `PATCH`
  arquiva/restaura; Base arquivada responde 409; isolamento por tenant.
- **CA-5** Rotas `/rules` respondem 404 (não existem) e
  `KnowledgeKind.COMPANY_RULE` não existe no código.
- **CA-6** `ensure_primary_base` cria "Conhecimento principal" quando não há
  Base e devolve a existente quando há; `PATCH is_primary=true` move a marca;
  arquivar a principal responde 409.
- **CA-7** `POST /agents` aceita e devolve os sete campos novos; `PATCH` com
  `profile_excluded_fields=["campo_inexistente"]` responde 422; change request
  com esses campos é aprovada e aplicada.
- **CA-8** Template v2 carrega; teste do template falha com `target.field`
  inexistente (teste cria template inválido em `tmp_path`).
- **CA-9** `build_onboarding_preview` com respostas completas gera
  `company_profile` preenchido, `policies` por categoria, FAQs/catalog e
  `agent_behavior`; não gera FAQ de identidade/endereço/horário/pagamento;
  `completion_score` segue a fórmula de §6.
- **CA-10** Publicar run v2 grava o Perfil (merge sem apagar campo omitido),
  cria políticas rastreadas por `source_code`, republicar em nova revisão
  atualiza em vez de duplicar, e devolve `agent_behavior_pending=true` quando
  há respostas de comportamento.
- **CA-11** Publicar run v1 em rascunho responde 409; `POST onboarding-runs`
  com `template_code=default_business_v1` ou `template_version=1` responde
  422 com a mensagem de §5.
- **CA-12** Migration: cenário semeado com (a) Base com 1 Agent e regras
  `agent.tone`/`agent.boundaries`, (b) Base com 2 Agents e as mesmas regras,
  (c) regra manual, (d) FAQs sintéticas de onboarding. Após `upgrade`: em (a)
  o Agent tem `communication_tone`, `emoji_usage`, `handoff_rules`,
  `never_promise` preenchidos e regras arquivadas; em (b) regras arquivadas e
  Agents intactos; em (c) `kind=policy` com `category=other`; em (d) Perfil
  preenchido e FAQs arquivadas; `company_rules` não existe; `alembic check`
  limpo. Teste em `tests/test_migration_0003.py` usando `alembic downgrade` →
  seed por SQL → `upgrade`.
- **CA-13** Indexação da Base principal gera fontes `company_profile`
  (até 4) e `policy`; `search_structured_knowledge` devolve políticas em
  `rules` (não em `evidence`) e fontes `company_profile` em `evidence` para
  **qualquer** Agent da Company, inclusive um não associado à Base
  principal, respeitando `profile_excluded_fields` do Agent.
- **CA-14** Playground: Agent com `never_promise=["resultado garantido"]`
  recebe prompt contendo a linha "Nunca prometa: resultado garantido" no
  bloco de instruções (teste com provider fake inspecionando o prompt).
- **CA-15** Frontend: `npm run lint`, `npm test -- --run`, `npm run build`
  verdes; teste de `agentForm.ts` cobre conversão dos campos novos; teste de
  `knowledgeApi` cobre `policies`.
- **CA-16** `docs/API.md`, `docs/backend/MAPA.md`, `docs/features/KNOWLEDGE.md`
  e `KNOWLEDGE_ONBOARDING_AND_RAG.md` refletem Perfil, políticas, Base
  principal e campos do Agent.

## Impacto

| Área | Mudança |
|---|---|
| Módulos | `companies` (profile), `knowledge` (policy, primary, template v2, preview, publish, indexing), `agents` (campos), `ai` (retrieval, context_builder, schemas), `frontend` |
| Tabelas e migration | `company_profiles` nova; `customer_policies` nova; `agents` +7 colunas; `knowledge_bases.is_primary`; `structured_knowledge_embeddings.id` PK, `knowledge_id` nullable e `kind` com enum próprio `StructuredSourceKind`; `knowledge_onboarding_publications.target_kind` novos valores (`policy`, `agent_behavior`) e `action` novo valor (`archived`); `company_rules` removida |
| Variáveis de ambiente | nenhuma |
| API (`docs/API.md`) | §4 Perfil; §7 políticas, `is_primary`, preview/publish novos campos, remoção de `/rules`; §6 campos do Agent |
| Frontend | aba Políticas; AgentForm; SettingsPage Perfil; Onboarding v2; tipos |
| Workers e scripts | `scripts/seed_barbershop_knowledge_demo.py` passa a semear Perfil e políticas em vez de regras |

## Decisões tomadas

- Perfil na Company, não na Base (D3). Refinamento por Agent em
  `profile_extra_context` e `profile_excluded_fields`, nunca no Perfil.
- `kind=policy` novo e `company_rule` removido (D2), para não deixar dois
  conceitos quase iguais.
- `agent_behavior` do onboarding não publica no Agent pelo run: evita escolher
  "qual Agent" quando há vários; a UI do Agent (0004) consome as respostas.
- `structured_knowledge_embeddings` ganha `id` próprio porque o Perfil não é
  uma linha de `knowledge`.
- Template v2 com `target` executável em vez de manter `destinations`
  descritivo: elimina a divergência JSON × código apontada em TECNICO.

## Riscos e pontos em aberto

- Migration com lógica de dados; mitigada pelo CA-12 e por rodar em cópia do
  banco de dev antes do merge.
- Frontend grande mesmo no "mínimo"; se o PLANO mostrar que a aba Onboarding
  v2 não cabe, ela pode ficar somente leitura nesta spec e ser refeita em
  0004, desde que o CA-10 continue coberto por testes de API.
- `completion_score` e `profile_completion` são heurísticas; ajustar pesos é
  mudança de produto, registrada em `PRODUCT.md` quando ocorrer.
