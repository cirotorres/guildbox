# GuildBox — API para o frontend

Referência prática do contrato HTTP existente. A fonte executável continua
sendo o OpenAPI da aplicação:

- Swagger: `http://localhost:8000/docs`
- OpenAPI JSON: `http://localhost:8000/openapi.json`
- base da API: `http://localhost:8000/api/v1`

## 1. Onde cada coisa fica

| Responsabilidade | Arquivo/pasta |
|---|---|
| criação da aplicação | `backend/app/main.py` |
| prefixos e módulos HTTP | `backend/app/api/router.py` |
| autenticação e tenant do token | `backend/app/api/deps.py` |
| variáveis de ambiente | `backend/app/core/config.py` e `.env.example` |
| tratamento de erros | `backend/app/core/exceptions.py` |
| autenticação | `backend/app/auth/` |
| empresa e usuários | `backend/app/companies/` |
| canais | `backend/app/channels/` |
| funcionários virtuais | `backend/app/agents/` |
| conhecimento estruturado | `backend/app/knowledge/` |
| documentos | `backend/app/documents/` |
| IA e Playground | `backend/app/ai/` |
| conversas e outbox | `backend/app/conversations/` |
| tarefas assíncronas | `backend/app/workers/tasks.py` |
| migrations | `backend/migrations/versions/` |
| testes de contrato/fluxo | `backend/tests/` |

Cada módulo segue, quando necessário:

`router.py → schemas.py → service.py → repository.py → models.py`

- `router`: HTTP, autenticação e serialização;
- `schemas`: corpo de entrada e resposta pública;
- `service`: regras de negócio;
- `repository`: consultas;
- `models`: persistência.

O frontend nunca deve reproduzir regras do `service.py`.

## 2. Regras comuns de consumo

- Todas as rotas, exceto autenticação pública, webhook e `/health`, exigem:
  `Authorization: Bearer <access_token>`.
- A Company nunca é enviada pelo frontend. O backend a obtém do JWT.
- Login usa `application/x-www-form-urlencoded`; o campo `username` recebe o
  e-mail.
- Demais formulários usam JSON, exceto upload de documento, que usa
  `multipart/form-data`.
- `PATCH` altera somente os campos enviados.
- Datas são ISO 8601.
- IDs são UUIDs internos. IDs externos da Zernio não devem ser editáveis.
- Erro de domínio: `{"detail": "mensagem"}`.
- Erros esperados: `401` sessão inválida, `403` sem permissão, `404` recurso
  inexistente ou de outro tenant, `409` conflito e `422` corpo inválido.
- Não existe refresh token. Ao receber `401`, limpar a sessão e solicitar login.
- Durante a fase de teste, não bloquear nem esconder ações usando
  `company.plan`.

### Cliente TypeScript mínimo

```ts
const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000/api/v1";

export async function api<T>(
  path: string,
  init: RequestInit = {},
  token?: string,
): Promise<T> {
  const headers = new Headers(init.headers);
  if (!(init.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (token) headers.set("Authorization", `Bearer ${token}`);

  const response = await fetch(`${API_URL}${path}`, { ...init, headers });
  if (response.status === 204) return undefined as T;
  const data = await response.json();
  if (!response.ok) throw new Error(data.detail ?? "Falha na requisição.");
  return data as T;
}
```

O CORS é configurado por `CORS_ALLOWED_ORIGINS`, como lista JSON de origens
exatas. Em desenvolvimento, `http://localhost:5173` já é o padrão. Não use
origem curinga quando houver credenciais ou cabeçalho `Authorization`.

## 3. Autenticação

As rotas abaixo são públicas, exceto `GET /auth/me`, que exige Bearer token.

| Método e endpoint | O que faz | Como usar |
|---|---|---|
| `POST /auth/signup` | cria Company + Owner e autentica | cadastro inicial; envia `company_name`, `owner_name`, `email`, `password` |
| `POST /auth/login` | autentica e retorna JWT | enviar form URL encoded com `username=email` e `password` |
| `POST /auth/forgot-password` | solicita recuperação sem revelar se o e-mail existe | formulário “Esqueci minha senha” |
| `POST /auth/reset-password` | troca a senha usando o token recebido | página aberta pelo link do e-mail |
| `GET /auth/me` | retorna usuário e role atuais | hidratar sessão e proteger rotas |
| `GET /auth/invitation?token=...` | mostra empresa/e-mail de convite válido | prévia pública antes do cadastro do Operator |
| `POST /auth/accept-invitation` | cria Operator e autentica | envia `token`, `name`, `password` |

Exemplo de login:

```ts
const form = new URLSearchParams({
  username: email,
  password,
});

const session = await fetch(`${API_URL}/auth/login`, {
  method: "POST",
  headers: { "Content-Type": "application/x-www-form-urlencoded" },
  body: form,
}).then((response) => response.json());
```

Persistir apenas o necessário para a sessão. Nunca registrar o token em logs.

## 4. Empresa, equipe e convites

| Método e endpoint | Permissão | Uso na interface |
|---|---|---|
| `GET /companies/me` | autenticado | nome, ID, plano informativo e criação da empresa |
| `PATCH /companies/me` | Owner | editar o nome da empresa |
| `GET /companies/users` | Owner | listar Owner e Operators |
| `DELETE /companies/users/{user_id}` | Owner | remover um Operator |
| `GET /companies/invitations` | Owner | listar convites pendentes |
| `POST /companies/invitations` | Owner | convidar Operator com `{"email":"..."}` |
| `DELETE /companies/invitations/{invitation_id}` | Owner | revogar convite |
| `GET /companies/me/readiness` | autenticado | checklist de prontidão da operação (Home e Agent) |
| `GET /companies/me/profile` | autenticado | Perfil da Empresa (cria vazio na primeira leitura) com `completion` |
| `PUT /companies/me/profile` | Owner | substitui o Perfil inteiro |

Não existe edição de avatar, nome do usuário ou troca de plano. Use iniciais como
avatar no MVP e não apresente controles sem endpoint.

### Prontidão da operação

`GET /companies/me/readiness` (qualquer usuário da Company) devolve:

```json
{
  "score": 40,
  "level": "testable",
  "steps": [
    {"code": "channel_connected", "status": "done", "title": "Conectar um canal",
     "detail": "Instagram @loja conectado", "href": "/app/canais"},
    {"code": "company_profile", "status": "attention", "title": "Contar sobre a empresa",
     "detail": "Perfil 40% preenchido: faltam endereço e horário de atendimento",
     "href": "/app/conhecimento/onboarding"}
  ],
  "next_step_code": "company_profile"
}
```

Passos, na ordem: `channel_connected` (15), `company_profile` (25, `done`
com completude ≥ 70), `offers` (15), `agent_created` (15),
`playground_tested` (10), `agent_active` (15), `knowledge_indexed` (5).
`status` é `done`, `pending` ou `attention`; `score` soma os pesos dos
`done`; `level` 0–39 `incomplete`, 40–69 `testable`, 70–89 `assisted`, 90–100
`ready`; `next_step_code` é o primeiro passo não concluído. Orienta, não
bloqueia ativação.

### Perfil da Empresa

Fatos institucionais da Company, compartilhados por todos os Funcionários
Virtuais: nome público, segmento, descrição, ofertas, diferenciais, o que não
atende, endereço, ponto de referência, horário, feriados, pagamento, acesso e
contatos oficiais. Não pertence a nenhuma Base de Conhecimento.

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

- `PUT` é substituição completa: campo omitido vira `null` ou lista vazia;
  repetir o mesmo conteúdo não incrementa `content_version`.
- Limites: `public_name` e `segment` 120, `short_description` 800,
  `address`/`service_hours`/`holidays` 600, `reference_point` 200,
  `parking_or_access` 800; listas com até 20 itens (`not_served` 30) de até
  300 caracteres. Excesso responde 422.
- `completion` (0 a 100) pondera nome 15, segmento 10, descrição 15, ofertas
  15, endereço 10, horário 15, pagamento 10, contatos 5 e diferenciais 5.
- Um Funcionário pode complementar ou filtrar o Perfil só para si
  (`profile_extra_context`, `profile_excluded_fields`, §6) sem alterá-lo.

## 5. Canais

| Método e endpoint | Permissão | Uso na interface |
|---|---|---|
| `GET /channels` | autenticado | cards e filtro de canais |
| `POST /channels` | Owner | cria registro lógico com `type` e `name`; nasce inativo |
| `GET /channels/{channel_id}` | autenticado | detalhe do canal |
| `POST /channels/{channel_id}/connection` | Owner | cria/reusa Profile e inicia OAuth |
| `POST /channels/{channel_id}/connection/health` | Owner | consulta token e permissões |
| `POST /channels/{channel_id}/connection/disconnect` | Owner | desconecta após confirmação |
| `PATCH /channels/{channel_id}` | Owner | renomeia ou muda `is_active` |
| `DELETE /channels/{channel_id}` | Owner | remove o canal |

Exemplo:

```json
{
  "type": "instagram",
  "name": "Instagram principal"
}
```

Conexão:

- somente Instagram deve aparecer como opção funcional;
- `external_account_id` permanece exclusivamente no backend;
- `POST /connection` retorna apenas `authorization_url` e
  `connection_status`; o frontend navega para essa URL;
- a mesma ação serve para reconectar quando o estado é `needs_reconnect`;
- o vínculo só vira `connected` pelo webhook `account.connected`;
- a tela pode consultar `GET /channels/{id}` enquanto o estado for `pending`;
- o callback público `/channels/zernio/callback` é usado somente pela Zernio:
  ele descarta parâmetros externos e redireciona à tela do canal;
- saúde retorna estado normalizado, `needs_reconnect`, `can_post` e
  `can_fetch_analytics`, nunca token ou lista bruta de permissões;
- desconexão recebe `{"confirmation":"DESCONECTAR"}`, desabilita o canal e
  preserva conversas/mensagens;
- um canal conectado ou com conexão pendente precisa ser desconectado antes de
  o registro lógico ser removido.

Estados públicos:

- `connection_status`: `not_connected`, `pending`, `connected`,
  `needs_reconnect` ou `disconnected`;
- `health_status`: `unknown`, `healthy`, `warning` ou `error`;
- `external_username` é apenas o nome público da conta; IDs de Profile e
  Account não são retornados.

`POST /webhooks/zernio` é exclusivo da Zernio. O frontend nunca o chama.

Eventos aceitos:

- `message.received`: persiste entrada e job antes do `202`;
- `message.sent`, `message.delivered`, `message.read` e `message.failed`:
  atualizam a Message outbound de forma monotônica;
- `account.connected`: resolve a Company pelo Profile e associa a conta ao
  único Channel pendente da mesma plataforma;
- `account.disconnected`: desabilita o canal e marca desconectado ou com
  necessidade de reconexão;
- eventos recebidos antes do receipt HTTP ficam em
  `pending_reconciliation` e são reaplicados quando o ID externo é persistido;
- redelivery com o mesmo ID é deduplicado; reutilização do ID com outro status
  retorna `409`.

No Instagram, a Zernio documenta `message.sent` e `message.read`. O evento
`message.delivered` não é emitido separadamente e `message.failed` atualmente é
específico do WhatsApp.

## 6. Funcionários Virtuais

| Método e endpoint | Permissão | Uso na interface |
|---|---|---|
| `GET /agents?channel_id=` | autenticado | lista geral ou por canal |
| `GET /agents/suggestions` | autenticado | sugestões de nome, objetivo, personalidade e identificação a partir do Perfil |
| `POST /agents` | Owner | cria Agent pausado (associado à Base principal por padrão) |
| `GET /agents/{agent_id}` | autenticado | detalhe/configuração |
| `PATCH /agents/{agent_id}` | Owner | publica alterações diretamente |
| `DELETE /agents/{agent_id}` | Owner | remove |
| `POST /agents/{agent_id}/activate` | autenticado | ativa e pausa o Agent ativo anterior do canal |
| `POST /agents/{agent_id}/pause` | autenticado | pausa |
| `GET /agents/{agent_id}/knowledge-bases` | autenticado | bases vinculadas |
| `PUT /agents/{agent_id}/knowledge-bases` | Owner | substitui todos os vínculos |

Campos principais de criação:

```json
{
  "channel_id": "uuid",
  "name": "Recepcionista",
  "objective": "Responder dúvidas sobre a empresa.",
  "personality": "Prestativa e objetiva.",
  "communication_tone": "Profissional",
  "behavior_rules": ["Não inventar informações."],
  "timezone": "America/Fortaleza",
  "weekly_schedule": {
    "monday": [{"start": "08:00", "end": "18:00"}]
  },
  "outside_hours_behavior": "ignore_messages",
  "outside_hours_message": null,
  "appointments_enabled": false,
  "emoji_usage": "few",
  "disclosure": "Sou a assistente virtual da empresa.",
  "handoff_rules": ["cliente irritado"],
  "forbidden_topics": ["diagnóstico médico"],
  "never_promise": ["resultado garantido"],
  "profile_extra_context": "Atendo somente a unidade Aldeota.",
  "profile_excluded_fields": ["address"]
}
```

Comportamento e refinamento (todos opcionais, também aceitos em `PATCH` e em
`changes` de change requests):

- `emoji_usage`: `none`, `few` (padrão) ou `moderate`;
- `disclosure`: como se identificar, até 600 caracteres;
- `handoff_rules`, `forbidden_topics`, `never_promise`: listas de até 30
  itens de até 300 caracteres; para limpar envie `[]` (nulo responde 422);
- `profile_extra_context`: texto dizível que só este Agent conhece, até 1500;
- `profile_excluded_fields`: campos do Perfil que este Agent não usa; só
  nomes de campos do Perfil (§4), valor desconhecido responde 422.

Criação e onboarding (spec 0004):

- `knowledge_base_ids` (só em `POST`, não persistido no Agent): omitido ou
  nulo associa a Base principal, criando "Conhecimento principal" se a
  Company não tiver Base; lista explícita é respeitada (inclusive `[]`); Base
  de outra Company responde 404.
- `apply_onboarding_run_id` (em `POST` e `PATCH`, não persistido): id do run
  de onboarding publicado cujas respostas de comportamento o formulário
  aplicou. O backend marca `agent_behavior_applied_at` no run e
  `agent_behavior_pending` passa a `false`. Sem o campo a pendência não muda;
  run de outra Company responde 404 (sem criar o Agent); run não publicado,
  409. Não é aceito em change requests.
- `GET /agents/suggestions` responde `{available, objective, personality,
  disclosure, name_examples}` gerados por templates fixos a partir do Perfil,
  sem modelo de IA; Perfil vazio responde `available=false`.

Agenda `{}` significa disponível 24/7. Para um dia explicitamente fechado, use
esse dia com lista vazia. `automatic_reply` exige `outside_hours_message`.
`appointments_enabled` controla se este Agent pode entrar no pipeline de
agendamento conversacional. O padrão é `false`; deixe ligado somente para
Funcionários Virtuais de empresas que realmente trabalham com reservas.

### Aprovação de alterações

| Método e endpoint | Permissão | Uso |
|---|---|---|
| `GET /agents/change-requests` | autenticado | lista propostas visíveis ao papel atual |
| `GET /agents/change-requests/{request_id}` | autenticado | detalhe |
| `POST /agents/{agent_id}/change-requests` | Operator | propõe alterações em `changes` |
| `POST /agents/change-requests/{request_id}/approve` | Owner | publica proposta |
| `POST /agents/change-requests/{request_id}/reject` | Owner | rejeita; pode enviar `note` |

Owner edita diretamente. Operator deve usar change request; a UI não deve chamar
`PATCH /agents/{id}` para Operator.

## 7. Bases de Conhecimento

### Bases

| Método e endpoint | Permissão | Uso |
|---|---|---|
| `GET /knowledge/bases?include_archived=` | autenticado | lista |
| `POST /knowledge/bases` | Owner | cria com `name` e `description` opcional |
| `POST /knowledge/bases/primary` | Owner | devolve a Base principal, criando "Conhecimento principal" se faltar (idempotente, 200) |
| `GET /knowledge/bases/{base_id}` | autenticado | detalhe |
| `PATCH /knowledge/bases/{base_id}` | Owner | edita, arquiva pelo `status` ou marca como principal com `is_primary: true` |
| `POST /knowledge/bases/{base_id}/structured-index` | Owner | reindexa: 202 `{"status": "queued"}` com reindexação automática; 200 com `{indexed, deleted, skipped}` sem ela |

`KnowledgeBase` também retorna o estado do índice semântico estruturado:

- `structured_index_status`: `pending` (modo manual), `queued`, `indexing`,
  `ready` ou `failed`;
- `structured_index_error`: motivo da última falha, quando `failed`;
- `structured_index_version`: versão de `content_version` que foi indexada;
- `structured_indexed_at`: data/hora da última indexação bem-sucedida.

Reindexação automática (spec 0007): quando Políticas, FAQ, Produtos ou
Serviços mudam (ou o Perfil, para a Base principal), a Base fica `queued` e um
worker a reindexa em segundo plano (`indexing` → `ready`); a UI só mostra
"Atualizando conhecimento…". Com `STRUCTURED_INDEX_AUTO_ENABLED=false`, a Base
fica `pending` até o Owner reindexar. Pedido manual com a automática ligada
força a reconstrução. Uma Base `queued`/`indexing` parada é reenviada
automaticamente (recuperação de órfãos).

Base principal: cada Company tem no máximo uma (`is_primary`). É onde o Perfil
da Empresa é indexado; ele chega a todos os Agents, mesmo os não associados a
ela. `PATCH {"is_primary": true}` move a marca (só aceita `true`, Base ativa).
Arquivar a principal responde 409 "A Base principal não pode ser arquivada.
Marque outra Base como principal antes.". Se não existir, a primeira
publicação de onboarding cria "Conhecimento principal".

### Políticas, FAQ, produtos e serviços

Todos usam a mesma convenção:

| Recurso | Criar/listar na Base | Obter/editar item |
|---|---|---|
| políticas | `/knowledge/bases/{base_id}/policies` | `/knowledge/policies/{item_id}` |
| FAQ | `/knowledge/bases/{base_id}/faqs` | `/knowledge/faqs/{item_id}` |
| produtos | `/knowledge/bases/{base_id}/products` | `/knowledge/products/{item_id}` |
| serviços | `/knowledge/bases/{base_id}/services` | `/knowledge/services/{item_id}` |

- `POST` cria e exige Owner.
- `GET` lista/obtém e aceita qualquer usuário autenticado.
- `PATCH` edita, altera disponibilidade ou arquiva e exige Owner.
- Listagens aceitam `include_archived=true`.

Corpos mínimos:

```json
{"title":"Trocas","content":"Trocas em até 7 dias.","category":"exchange_return","priority":100}
```

Políticas são textos que podem ser ditos ao cliente. `category`:
`cancellation`, `rescheduling`, `exchange_return`, `warranty`, `delay`,
`payment` ou `other` (padrão); listagem ordenada por `priority, title`. As
antigas rotas `/rules` e `/knowledge/rules/{id}` foram removidas (404); regras
existentes viraram políticas `other` ou comportamento do Agent (migração da
spec 0003).

```json
{"question":"Qual o horário?","answer":"Segunda a sexta, 8h às 18h."}
```

```json
{"name":"Produto A","price_mode":"fixed","price_amount":"29.90"}
```

```json
{"name":"Consulta","price_mode":"on_request","requires_scheduling":true}
```

Use `price_mode`, `availability` e `status` retornados pelo OpenAPI; não crie
enums paralelos no frontend.

### Onboarding interno de conhecimento

O onboarding cria um rascunho guiado para preencher uma Base de Conhecimento sem
depender de Google Forms ou upload de PDF. A UI deve sempre mostrar o preview
antes da publicação.

| Método e endpoint | Permissão | Uso |
|---|---|---|
| `GET /knowledge/onboarding-templates` | autenticado | lista templates editáveis disponíveis |
| `GET /knowledge/onboarding-templates/{template_code}` | autenticado | retorna seções (`scope`), perguntas, tipos e `target` de cada pergunta |
| `POST /knowledge/onboarding-runs` | Owner | cria o rascunho da Company; só `default_business_v2`/versão 2 (padrão), outro valor responde 422 |
| `GET /knowledge/onboarding-runs` | autenticado | lista runs da Company (inclui os antigos, com `knowledge_base_id`) |
| `GET /knowledge/onboarding-runs/{run_id}` | autenticado | consulta rascunho, preview e estado |
| `PATCH /knowledge/onboarding-runs/{run_id}` | Owner | substitui respostas e recalcula preview |
| `POST /knowledge/onboarding-runs/{run_id}/preview` | Owner | recalcula preview sem publicar |
| `POST /knowledge/onboarding-runs/{run_id}/publish` | Owner | grava o Perfil e publica Políticas, FAQ, Produtos e Serviços na Base principal |
| `POST /knowledge/onboarding-runs/{run_id}/revisions` | Owner | cria novo rascunho a partir de um run publicado |

Desde a spec 0004 o onboarding pertence à Company, não a uma Base. As rotas
`/knowledge/bases/{id}/onboarding-runs*` foram removidas (404).

- Há no máximo **um rascunho por Company** (`draft` ou `ready_to_publish`).
  `POST` com rascunho aberto responde 409 com
  `{"detail": {"message": "...", "draft_run_id": "<uuid>"}}`.
- `KnowledgeOnboardingRunOut` traz `knowledge_base_id` (nulo nos runs da
  Company), `published_base_id` (onde foi publicado) e
  `agent_behavior_pending` (publicado com respostas de comportamento ainda não
  aplicadas a um Agent).
- Publicar usa a Base principal (criada se faltar). Um rascunho legado que
  ainda tenha `knowledge_base_id` publica nessa Base.
- `POST /revisions` em run não publicado responde 409; as respostas são
  copiadas (códigos que o template atual não conhece são descartados).

Publicar onboarding também altera o conteúdo estruturado da Base e deixa
`structured_index_status=pending` até uma nova indexação.

As perguntas são mantidas no backend em:

```text
backend/app/knowledge/onboarding_templates/default_business_v2.json
```

Cada pergunta declara um `target` executável e cada seção um `scope`:

```json
"target": {"type": "company_profile", "field": "public_name"}
"target": {"type": "agent", "field": "communication_tone"}
"target": {"type": "knowledge", "kind": "faq"}
"target": {"type": "knowledge", "kind": "policy", "category": "cancellation"}
"target": {"type": "catalog", "kind": "service"}
```

Seções: `business_identity`, `essential_info`, `customer_policies`, `catalog`,
`guided_faq` (`scope=company`) e `agent_behavior` (`scope=agent`). O template
`default_business_v1` continua legível para runs antigos, mas não cria nem
publica execuções.

Edite esse arquivo para adicionar, remover, reordenar ou ajustar perguntas e
categorias. Preserve o `code` de perguntas já usadas, pois ele identifica
respostas e publicações.

Exemplo mínimo:

```json
{
  "template_code": "default_business_v2",
  "template_version": 2,
  "answers": {
    "business.public_name": "Empresa Exemplo",
    "business.segment": "serviços locais",
    "business.service_hours": "Segunda a sexta, das 08h às 18h.",
    "policy.cancellation": "Cancelamentos com 24h de antecedência não têm custo.",
    "agent.tone": "cordial, simples e objetivo",
    "services": [
      {
        "name": "Consulta inicial",
        "description": "Avaliação inicial do cliente.",
        "preco": "120.00",
        "duracao_minutos": 60,
        "exige_agendamento": true
      }
    ],
    "faqs": [
      {
        "pergunta": "Atendem online?",
        "resposta": "Sim, quando o serviço permitir atendimento remoto."
      }
    ]
  }
}
```

O retorno do preview separa:

- `company_profile` (só campos preenchidos);
- `policies` (`source_code`, `title`, `content`, `category`);
- `faqs`;
- `products`;
- `services`;
- `agent_behavior` (respostas da seção de comportamento);
- `completion_score`: completude do Perfil previsto × 0,7 + 10 por ter
  política, FAQ e item de catálogo;
- `skipped` (pendências e respostas descartadas por limite).

Não há mais FAQ sintética de identidade, endereço, horário ou pagamento: esses
dados vão para o Perfil.

Na publicação:

- o Perfil é preenchido por merge: campo ausente ou lista vazia não apaga o
  valor atual;
- produtos e serviços com mesmo nome na mesma base são atualizados;
- políticas e FAQ geradas pelo onboarding são rastreadas por `source_code`
  (uma nova revisão atualiza em vez de duplicar);
- `agent_behavior` não é aplicado a nenhum Agent: o run guarda as respostas e
  o retorno traz `agent_behavior_pending: true`; quem aplica é o formulário do
  Agent, que envia `apply_onboarding_run_id` (§6);
- publicar um rascunho v1 responde 409 "Template desatualizado. Crie uma nova
  revisão.";
- uma execução publicada não pode ser republicada; crie nova execução para
  revisar conteúdo.

Estado da UI atual:

- o onboarding da empresa fica em `/app/conhecimento/onboarding` ("Contar
  sobre a empresa"), uma seção por passo, rascunho salvo a cada troca de
  passo e Revisão com o preview; publicar leva à Base principal;
- na Base principal, a aba `Onboarding` é só um cartão com o link;
- o comportamento é respondido na etapa 2 do formulário do Funcionário, com as
  mesmas perguntas (`scope=agent`), sugestões do Perfil e pré-preenchimento
  pelo run publicado pendente;
- campos `services`, `products` e `faqs` usam componentes repetíveis na UI,
  embora sejam enviados como listas no mesmo payload da API;
- a UI bloqueia salvar, gerar preview e publicar enquanto existirem campos
  obrigatórios do template sem resposta;
- a UI mostra só as seções `scope=company`; o comportamento é configurado no
  formulário do Funcionário;
- quando uma execução está publicada (ou é um rascunho v1), a UI permite
  criar uma nova revisão no template atual com as respostas compatíveis;
- o preview de catálogo mostra descrição, categoria, preço, duração,
  disponibilidade e exigência de agendamento quando aplicável;
- o frontend deve recarregar a Base após publicação para atualizar Políticas,
  FAQ, Produtos e Serviços.

## 8. Agendamentos

Todos os endpoints ficam sob `/scheduling`. A Company é sempre derivada do
token; o frontend nunca envia `company_id`.

| Método e endpoint | Permissão | Uso |
|---|---|---|
| `GET /scheduling/services` | autenticado | lista somente serviços ativos, com duração e habilitados para agenda |
| `GET /scheduling/professionals?include_inactive=` | autenticado | lista profissionais, serviços e regras semanais |
| `POST /scheduling/professionals` | Owner | cria profissional com nome e fuso IANA |
| `PATCH /scheduling/professionals/{id}` | Owner | altera nome, fuso ou estado ativo |
| `PUT /scheduling/professionals/{id}/services` | Owner | substitui integralmente os serviços executados |
| `PUT /scheduling/professionals/{id}/availability` | Owner | substitui integralmente as janelas semanais |
| `GET /scheduling/availability-blocks` | autenticado | lista bloqueios, opcionalmente por profissional/período |
| `POST /scheduling/availability-blocks` | Owner | bloqueia um intervalo pontual |
| `DELETE /scheduling/availability-blocks/{id}` | Owner | remove bloqueio |
| `GET /scheduling/slots` | autenticado | calcula horários reais para serviço, data e profissional opcional |
| `GET /scheduling/appointments` | autenticado | lista reservas por período, profissional e status |
| `POST /scheduling/appointments` | Owner ou Operator | cria reserva manual confirmada |
| `GET /scheduling/appointments/{id}` | autenticado | retorna detalhes e snapshots |
| `POST /scheduling/appointments/{id}/cancel` | Owner ou Operator | cancela e registra usuário/motivo |

Fluxo da criação manual:

1. obtenha serviços e profissionais;
2. consulte `slots` com `service_id`, `target_date` e, se escolhido,
   `professional_id`;
3. envie exatamente um slot retornado para `POST /appointments`;
4. gere um UUID novo como `idempotency_key` e preserve-o ao repetir a mesma
   tentativa;
5. atualize a lista após a resposta.

Exemplo:

```json
{
  "service_id": "uuid",
  "professional_id": "uuid",
  "starts_at": "2026-07-28T09:00:00-03:00",
  "customer_name": "Cliente eventual",
  "customer_contact": "@cliente",
  "notes": "Primeira visita",
  "idempotency_key": "uuid"
}
```

Serviços e horários são operações de substituição: envie a configuração
completa que deve permanecer. Janelas sobrepostas são rejeitadas. Cancelamento
exige `{"reason":"..."}` e não apaga o histórico. O pipeline conversacional do
Agent ainda pertence ao S4; estes endpoints atendem administração e criação
manual.

## 9. Documentos

| Método e endpoint | Permissão | Uso |
|---|---|---|
| `POST /knowledge/bases/{base_id}/documents` | Owner | upload CSV/XLSX no campo multipart `file` |
| `GET /knowledge/bases/{base_id}/documents` | autenticado | lista e estados |
| `GET /knowledge/documents/{document_id}` | autenticado | detalhe/status |
| `GET /knowledge/documents/{document_id}/preview` | autenticado | linhas e esquema após processamento |
| `PATCH /knowledge/documents/{document_id}/archive` | Owner | arquivamento lógico |
| `POST /knowledge/documents/{document_id}/reprocess` | Owner | repete parsing |
| `POST /knowledge/documents/{document_id}/index` | Owner | gera chunks/embeddings |

Fluxo recomendado:

`upload → acompanhar status → preview → index → acompanhar index_status`

O frontend pode consultar o detalhe periodicamente enquanto houver
`queued/processing`. Não envie arquivo como JSON.

## 10. Playground e busca técnica

| Método e endpoint | Permissão | Uso |
|---|---|---|
| `POST /ai/agents/{agent_id}/playground` | autenticado | simula resposta sem persistir conversa nem enviar canal |
| `POST /ai/agents/{agent_id}/knowledge-search` | autenticado | inspeciona retrieval; tela técnica secundária |
| `POST /ai/agents/{agent_id}/catalog-lookup` | autenticado | consulta técnica do catálogo do Agent (spec 0006); não usar na UI de operação |

Playground:

```json
{"message":"Qual é o horário de atendimento?"}
```

A resposta inclui `answer`, `needs_human`, `sources`, `warnings`,
`persisted=false` e `channel_message_sent=false`. Exiba fontes e avisos.

Códigos de aviso adicionados na spec 0005 (sem mudança de contrato; também
gravados em `warning_codes` das mensagens): `context_truncated:system`,
`context_truncated:history`, `context_truncated:evidence`,
`retrieval_degraded`, `faq_direct_fallback`, `instruction_leak`. `sources`
pode trazer `kind=policy` e `kind=company_profile`.

Consulta técnica de catálogo:

```json
{"text":"barba","kind":"service","category":null,"max_price":"50","min_price":null,
 "sort":"relevance","limit":5,"only_available":false}
```

`limit` é obrigatório (1..20; fora disso, 422). Resposta: lista de itens com
`knowledge_id`, `knowledge_base_id`, `kind`, `name`, `description`,
`category`, `price_mode`, `price_amount` (decimal em texto), `currency`,
`availability`, `notes`, `duration_minutes`, `requires_scheduling`, `sku`,
`unit` e `score`. Agent de outra Company: 404.

Handoff por conhecimento insuficiente é regra da plataforma, não uma
configuração que o cliente precise repetir nas instruções do Agent:

- sem evidência recuperada **e** sem Perfil da Empresa publicado, o backend
  oferece atendimento humano sem chamar o modelo; com Perfil publicado, o
  modelo responde usando a Ficha da Empresa (spec 0005);
- se o modelo admitir que não possui informação segura mesmo havendo uma fonte
  parcialmente relacionada, o validador também marca `needs_human=true`;
- a resposta informa que solicitará atendimento humano e a Conversation passa
  para `waiting_human`;
- personalidade, objetivo e regras do Agent podem alterar o tom, mas não
  remover essa proteção.

## 11. Clientes, conversas e atendimento

| Método e endpoint | Permissão | Uso |
|---|---|---|
| `GET /conversations/customers` | autenticado | lista de contatos |
| `GET /conversations/customers/{customer_id}` | autenticado | detalhe |
| `GET /conversations` | autenticado | Inbox; filtra `conversation_status`, `customer_id`, `channel_id` |
| `GET /conversations/{conversation_id}` | autenticado | cabeçalho e estado |
| `GET /conversations/{conversation_id}/messages?limit=` | autenticado | histórico, até 200 itens |
| `POST /conversations/{conversation_id}/messages` | atendente atribuído | cria resposta humana idempotente e job de entrega |
| `POST /conversations/{id}/request-handoff` | autenticado | envia `reason` e coloca na fila humana |
| `POST /conversations/{id}/claim` | autenticado | usuário assume atendimento |
| `POST /conversations/{id}/release` | autenticado | libera e volta para fila humana |
| `POST /conversations/{id}/resume-ai` | Owner ou atendente atribuído | encerra handoff e devolve as próximas mensagens à IA |
| `POST /conversations/{id}/close` | autenticado | encerra |
| `POST /conversations/{id}/reopen` | Owner | reabre e limpa atribuição/handoff |
| `POST /conversations/{id}/reset-memory` | Owner | corta memória futura sem apagar histórico |

Estados:

- `open`: automação pode atuar;
- `waiting_human`: aguardando atendente; IA suspensa;
- `human_active`: atendente assumiu; IA suspensa;
- `closed`: encerrada.

`resume-ai` muda a conversa para `open`, remove a atribuição humana e limpa o
motivo do handoff. Mensagens recebidas enquanto a conversa estava em
`waiting_human` ou `human_active` permanecem no histórico e não são
reprocessadas; a automação atua a partir da próxima entrada.

Resposta humana:

```json
{
  "content": "Vou verificar para você.",
  "client_request_id": "25ea9d41-ca2d-41d6-8a56-a1bdf99ae972"
}
```

- a conversa precisa estar `human_active` e atribuída ao usuário autenticado;
- reutilizar o UUID com o mesmo autor/conteúdo retorna a mesma Message e job;
- reutilizar o UUID com dados diferentes retorna `409`;
- Message e job são gravados atomicamente;
- a resposta `202` inclui `message`, `job` e `created`;
- no modo `zernio_manual`, a entrega continua aguardando autorização individual
  do Owner.
- no modo `zernio_auto`, o job é despachado assim que a resposta é persistida,
  sem preencher os campos de autorização manual;
- `ZERNIO_SEND_ENABLED=false` bloqueia o claim e o despacho automático sem
  apagar o job pendente.

## 12. Outbox e envio Zernio

| Método e endpoint | Permissão | Uso |
|---|---|---|
| `GET /conversations/outbox/summary` | autenticado | saúde operacional |
| `GET /conversations/outbox/jobs` | autenticado | lista por `job_status`, `job_type`, `limit` |
| `GET /conversations/outbox/deliveries` | autenticado | preview de saídas por `job_status`, sem IDs externos |
| `POST /conversations/outbox/jobs/{job_id}/requeue` | Owner | reprocessa dead-letter |
| `POST /conversations/outbox/jobs/{job_id}/authorize-delivery` | Owner | autoriza uma única saída com `{"confirm":true}` |

Essa tela é administrativa e secundária. O preview retorna conteúdo, cliente,
canal, autor, tentativas, autorização e erros, mas nunca `accountId`,
destinatário externo ou ID externo da conversa. O frontend não controla
`CHANNEL_DELIVERY_MODE`, `ZERNIO_SEND_ENABLED` nem credenciais; são
configurações exclusivas do servidor.

Antes de autorizar, o Owner deve revisar o conteúdo no preview, abrir a conversa
quando precisar de contexto adicional e confirmar o job exato.

No modo `zernio_auto`, a autorização individual não é utilizada. O Outbox
continua registrando tentativas, recibo, falhas incertas e dead-letter. Apenas
Channel ativo, conectado, com conta externa e sem proibição de postagem pode
entregar.

## 13. Funcionalidades ainda sem contrato HTTP

Não criar integração fictícia para:

- automação outbound por Company/Channel/Agent;
- dashboard agregado e notificações;
- avatar e preferências do usuário;
- Stripe, créditos e gestão de plano;
- WhatsApp e Messenger;
- relatórios e fluxos de automação;
- paginação por cursor.

Essas lacunas estão ordenadas em [ROADMAP.md](ROADMAP.md).
