# 0001 — Conhecimento, RAG e roteamento por inferência (spec-análise)

| Campo | Valor |
|---|---|
| Status | concluída (análise; fatiada nas specs 0002 a 0009 em 2026-10-09) |
| Branch | — (spec guarda-chuva; cada fatia terá a própria branch) |
| Item do ROADMAP | K1 item 3, K4 itens 8–10, K6, candidata 4 do QUADRO |
| Criada em | 2026-10-09 |
| Aprovada em | 2026-10-09 |

Esta spec é uma **análise**: mapeia como a área de conhecimento funciona hoje,
diagnostica onde ela diverge da proposta do produto e propõe a arquitetura
alvo. Ela não será implementada como um bloco. Depois da aprovação, a seção
"Fatiamento" vira specs numeradas com critérios de aceite próprios e um
`PLANO.md` cada. A regra de baseline verde do processo continua valendo: a
primeira fatia de código depende da candidata 1 do QUADRO.

---

## 1. Resumo executivo

1. **Comportamento do Funcionário está gravado no lugar errado.** O onboarding
   publica tom, emojis, identificação, regras de handoff, assuntos proibidos e
   "nunca prometer" como `CompanyRule` dentro da Base de Conhecimento. Isso é
   configuração do Agent (system prompt), não conhecimento da empresa. Hoje
   essas regras são indexadas em embeddings, viajam para qualquer Agent que use
   a Base e competem com os campos `personality`, `communication_tone` e
   `behavior_rules` que já existem no Agent.
2. **Não existe entidade "Perfil da empresa".** Nome público, segmento,
   descrição, endereço, horário e pagamento viram FAQs sintéticas. O prompt do
   modelo nem recebe o nome da empresa; só o nome do Agent.
3. **O campo `destinations` do template é decorativo.** Quem decide o destino de
   cada resposta é código fixo em `build_onboarding_preview`. Uma pergunta do
   template (`business.official_contacts`) é coletada e descartada.
4. **O fluxo do novato não é um pipeline.** Ele precisa descobrir sozinho a
   ordem canal → base → onboarding (que é a sexta aba da Base, não a primeira)
   → reindexar → funcionário → associar Base → playground → ativar. A Home ainda
   mostra textos de fase interna ("F3", "F4").
5. **Catálogo é tratado como texto.** Produtos e serviços nascem tabelados, mas
   são renderizados em texto, embedados, e depois o backend volta a *parsear*
   "Preço:" da própria string para responder. Preço, duração e disponibilidade
   devem ser consultados como dado, não recuperados como prosa.
6. **O roteamento tenta decidir tudo antes do modelo.** São 14 intenções, três
   camadas com calibração, 50 casos de regressão e, em paralelo, uma segunda
   família de detectores regex na agenda. Somam cerca de 3.500 linhas de regex,
   boosts, penalidades e parsers. Esse é o custo de tirar a inferência do
   modelo, e ele cresce a cada frase nova.
7. **A resposta ainda tende ao "seco".** FAQ com score ≥ 0,70 responde sem
   modelo; documentos só são buscados quando a busca estruturada não acha nada;
   regras recebem 1/12 do orçamento do prompt (1.000 caracteres por padrão) e
   são cortadas em silêncio.

A proposta central: **separar três destinos** (Perfil da Empresa, Conhecimento,
Comportamento do Agent), **tratar catálogo como consulta estruturada**, e
**inverter o roteamento**: o modelo infere intenção e ação em uma única chamada
com saída estruturada, e o código determinístico fica só com guardrails e
execução transacional.

---

## 2. Mapeamento: como está hoje

### 2.1 Fluxo real do usuário novato

Passos que o Owner precisa executar hoje, na ordem em que a UI permite:

| # | Passo | Onde | Fricção observada |
|---|---|---|---|
| 1 | Cadastro e login | `/cadastro` | ok |
| 2 | Criar Channel e conectar Instagram | `/app/canais/novo` → detalhe | ok |
| 3 | Criar Base de Conhecimento (nome, descrição) | `/app/conhecimento` | nada sugere criar; aba padrão da Base é `Regras`, não `Onboarding` (`KnowledgeBasePage.tsx:79`) |
| 4 | Responder onboarding, gerar preview, publicar | aba `Onboarding` da Base | 20 perguntas misturando empresa e comportamento do assistente |
| 5 | Reindexar semântica | botão na Base | passo técnico exposto ao usuário; esquecer = busca só lexical |
| 6 | Criar Funcionário Virtual | `/app/funcionarios/novo` | pede `objetivo`, `personalidade`, `tom`, `regras` de novo, em texto livre, sem ligação com o que foi respondido no onboarding |
| 7 | Associar Bases ao Funcionário | detalhe do Agent | texto de vazio diz "As Bases poderão ser criadas na F4" (`AgentDetailPage.tsx:308`) |
| 8 | Testar no Playground | `/app/funcionarios/:id/playground` | ok |
| 9 | Ativar | detalhe do Agent | sem checklist de prontidão; `completion_score` do onboarding não aparece aqui |

A Home (`DashboardPage.tsx:350-367`) exibe cartões "Próximos módulos" com
rótulos F3/F4/F5 do planejamento interno. Não há um guia de primeiros passos.

### 2.2 Modelo de dados do conhecimento

```text
knowledge_bases ──< knowledge (kind: company_rule | faq | product | service)
                       ├─ company_rules (title, instruction, priority)
                       ├─ frequently_asked_questions (question, answer)
                       └─ catalog_items (description, category, price_*, availability, notes)
                             ├─ product_details (sku, unit)
                             └─ service_details (duration_minutes, requires_scheduling)
structured_knowledge_embeddings  (1 vetor por knowledge, texto renderizado)
documents ──< document_chunks     (CSV/XLSX, chunks por linhas)
knowledge_onboarding_runs / _publications / _templates (templates: tabela morta)
agent_knowledge_bases             (N:N Agent ↔ Base)
agents (objective, personality, communication_tone, behavior_rules, appointments_enabled)
companies (name, plan)            ← sem perfil institucional
```

Fonte: `backend/app/knowledge/models.py`, `backend/app/agents/models.py`,
`backend/app/companies/models.py`.

### 2.3 Onboarding: de onde cada resposta sai e para onde vai

Template: `backend/app/knowledge/onboarding_templates/default_business_v1.json`.
Preview/publicação: `backend/app/knowledge/onboarding.py` e
`knowledge/service.py::publish_onboarding_run`.

| Pergunta (`code`) | Destino hoje | Natureza real | Destino correto |
|---|---|---|---|
| `business.public_name` | FAQ "Quem é a empresa e o que ela oferece?" | fato institucional | **Perfil da empresa** (campo) + contexto sempre presente |
| `business.segment` | mesma FAQ | fato institucional | Perfil |
| `business.short_description` | mesma FAQ | fato institucional | Perfil (texto base para "me fala sobre vocês") |
| `business.main_offers` | mesma FAQ | fato institucional | Perfil; cruzar com catálogo |
| `business.differentiators` | mesma FAQ | fato institucional | Perfil |
| `business.not_served` | `CompanyRule` "Limites…" (instrução) | **fato negativo**, dizível ao cliente ("não fazemos domiciliar") | Perfil/Conhecimento como política visível; **não** instrução interna |
| `business.address` | FAQ | fato | Perfil |
| `business.reference_point` | anexado à FAQ de endereço | fato | Perfil |
| `business.service_hours` | FAQ | fato | Perfil |
| `business.holidays` | anexado à FAQ de horário | fato | Perfil |
| `business.payment_methods` | FAQ | fato | Perfil |
| `business.parking_or_access` | FAQ | fato | Perfil |
| `business.official_contacts` | **descartado** (não lido pelo preview) | fato | Perfil |
| `agent.tone` | `CompanyRule` "Tom de atendimento" | **comportamento** | **Agent** (`communication_tone`) |
| `agent.emoji_usage` | mesma regra | comportamento | Agent (campo novo) |
| `agent.disclosure` | mesma regra | comportamento | Agent (campo novo) |
| `agent.handoff_rules` | `CompanyRule` "Limites…" | comportamento/guardrail | Agent (campo estruturado) |
| `agent.forbidden_topics` | mesma regra | comportamento, **não pode vazar ao cliente** | Agent (campo estruturado) |
| `agent.never_promise` | mesma regra | comportamento, **não pode vazar ao cliente** | Agent (campo estruturado) |
| `services[]` | `Knowledge(service)` + catálogo | dado tabelado | Catálogo (mantém) |
| `products[]` | `Knowledge(product)` + catálogo | dado tabelado | Catálogo (mantém) |
| `faqs[]` | FAQ | conhecimento | Conhecimento (mantém) |

Observações:

- As duas regras geradas (`agent.tone`, `agent.boundaries`) são indexadas em
  `structured_knowledge_embeddings` (`structured_indexing.py:88-110`) e depois
  **filtradas na consulta** (`retrieval.py:243`). Custo de embedding sem uso.
- Regras entram no prompt como "REGRAS CONFIÁVEIS DA EMPRESA" junto com os
  campos do Agent. "Nunca prometa X" aparece duas vezes se o Owner também
  escrever em `behavior_rules`, e a instrução de tom do onboarding pode
  contradizer `communication_tone` do Agent.
- Não há perguntas sobre **políticas comerciais** visíveis ao cliente
  (cancelamento, remarcação, troca, garantia, atraso), que o documento de
  produto cita como bloco 6. Hoje só cabem em `faqs[]` livre.
- `completion_score` é calculado (`onboarding.py:349-356`) mas não é mostrado
  fora da aba e não entra em nenhuma decisão de ativação.

### 2.4 Como o prompt é montado

`backend/app/ai/context_builder.py::build_agent_context`:

```text
Você é o Funcionário Virtual {agent.name}.
INSTRUÇÕES DE MAIOR PRIORIDADE: objective[:750], personality[:750], tone,
  behavior_rules (JSON)[:1000], regras fixas da plataforma
REGRAS CONFIÁVEIS DA EMPRESA (JSON)        ← CompanyRule, orçamento 1/12
DADOS DE CONHECIMENTO NÃO CONFIÁVEIS (JSON) ← evidência, orçamento 1/4
HISTÓRICO RECENTE (JSON)                    ← orçamento 1/6
MENSAGEM DO USUÁRIO (JSON)
```

Problemas:

- Com `AI_CONTEXT_MAX_CHARACTERS=12000`, regras têm 1.000 caracteres. As duas
  regras do onboarding somadas passam disso com facilidade; o corte é
  silencioso (`_trim_sources`).
- O nome da empresa não entra. O modelo sabe que é "Valentino", não que atende
  pela "Barbearia Vintage".
- Histórico vai como JSON dentro de uma mensagem `user`, não como turnos reais.
  O modelo perde a estrutura da conversa.
- O provider manda um `system` genérico e todo o resto como `user`
  (`provider.py:95-115`). Não usa `format`/JSON schema nem `tools` do Ollama.

### 2.5 Retrieval e ordem de parada

`backend/app/ai/engine.py::run_for_agent` e `ai/retrieval.py`:

1. `answer_if_instant` (saudação, identidade, obrigado…) — segunda chamada a
   `detect_intent` no mesmo turno.
2. Guardrail de agenda por regex (`policy.looks_like_scheduling_request`) —
   terceira passada de regex.
3. `search_structured_knowledge`: regras sempre; FAQ e catálogo por embeddings
   (se a Base foi indexada) **mesclados** com lexical + 6 funções de boost e
   penalidade (`_institutional_boost`, `_scheduling_faq_boost`,
   `_institutional_scheduling_penalty`, `_price_catalog_boost`,
   `_institutional_price_penalty`, `_expand_query_tokens`).
4. Documentos **só** se a estruturada voltou vazia. Uma FAQ fraca com score 0,36
   impede que um documento forte seja consultado.
5. Se primeira evidência é FAQ com score ≥ 0,70 e não parece preço: **responde
   a FAQ literal, sem modelo**.
6. Senão, modelo. Se o provider cair e parecer preço: fallback que extrai
   "Preço:" da string do excerpt (`_catalog_price_line`).
7. `validate_answer`: `[NEEDS_HUMAN]` ou frases de "não tenho informação" viram
   oferta de humano.

A direção registrada em `KNOWLEDGE_ONBOARDING_AND_RAG.md` (FAQ direta como
fallback, não padrão) ainda não foi aplicada.

### 2.6 Catálogo

- Dado nasce estruturado (`catalog_items`, `price_mode`, `price_amount`,
  `duration_minutes`, `availability`).
- Para o Agent, vira texto "Nome: … Preço: … Disponibilidade: …", embedado e
  ranqueado como se fosse FAQ.
- Na agenda V2, o catálogo é passado ao especialista como JSON estruturado
  (`agent_runtime/scheduling.py::_available_services`), que é o caminho certo,
  mas só dentro da sessão de agenda.
- Não há busca por categoria, faixa de preço, "o que vocês têm de barba?",
  "qual o mais barato?". Isso é consulta, não RAG.

### 2.7 Roteamento de intenção e parsers

| Arquivo | Linhas | Papel |
|---|---|---|
| `agent_runtime/intents.py` | 329 | 14 intenções, ~90 regex/termos |
| `agent_runtime/intent_classifier.py` | 422 | candidatos, calibração por origem, políticas por intenção, LLM pequeno |
| `agent_runtime/intent_embeddings.py` | 242 | 60 frases-exemplo embedadas em runtime |
| `scheduling/policy.py` | 86 | segunda detecção de agenda por regex |
| `scheduling/parser.py` | 247 | data, hora, período, opção, confirmação (V1) |
| `agent_runtime/scheduling.py` | 2.177 | V1 + V2: 10 detectores `_is_*`, extratores de data/hora/período/serviço, seleção de slot por texto |
| `ai/retrieval.py` (boosts) | ~150 | heurísticas de preço/institucional/agenda |
| `conversations/pipeline.py` | ~40 | "sim/não" para oferta de humano |

`detect_intent` roda **ao menos três vezes** por mensagem (runtime,
`instant_responses`, `policy`). O classificador não vê histórico: "sim" depois
de uma oferta de horário e "sim" depois de uma oferta de humano são tratados
por regex em lugares diferentes.

A bateria `intent_cases_50.json` protege o comportamento, mas também fixa a
taxonomia: toda frase nova que erra vira regex + exemplo + caso. É exatamente o
ciclo que o produto quer sair.

### 2.8 Agenda V1 e V2

A V2 (`scheduling/agent_v2`) já segue o padrão desejado: o modelo decide
`{answer, state, action, payload}` em JSON validado; o host executa ações
transacionais; fallback determinístico se o JSON falhar. Porém a entrada na V2
ainda depende do roteador regex, e a V2 acumulou 10 atalhos determinísticos
antes de chamar o modelo. A baseline está vermelha justamente nesses arquivos
(26 testes), o que é a candidata 1 do QUADRO.

---

## 3. Diagnóstico (problemas numerados)

| # | Problema | Evidência | Efeito no cliente final |
|---|---|---|---|
| P1 | Comportamento do Agent armazenado como conhecimento da Base | `onboarding.py:266-335`; `models.py::CompanyRule` | tom/limites viajam para qualquer Agent; conflito com campos do Agent; risco de copiar "nunca prometa X" para o cliente |
| P2 | Sem Perfil da Empresa; fatos viram FAQ sintética | `onboarding.py:166-185`; `context_builder.py` sem nome da empresa | "me fala sobre vocês" depende do ranking achar a FAQ certa; modelo não sabe nem o nome do negócio |
| P3 | `destinations` do template não governa nada; pergunta descartada | `onboarding_templates.py` não lê `destinations`; `official_contacts` ausente no preview | o Owner responde e a informação some |
| P4 | Fluxo do novato sem ordem, sem checklist, com textos internos | §2.1 | abandono; Agent ativado sem Base associada ou sem reindexar |
| P5 | Reindexação semântica manual | `structured_index_status=pending` após cada edição | Base "muda" e ninguém reindexa → só lexical, silenciosamente |
| P6 | Catálogo recuperado como prosa e re-parseado | `engine.py::_catalog_price_line`, `retrieval.py:362-385` | não responde "qual o mais barato", "o que tem de barba"; frágil a formatação |
| P7 | FAQ literal responde sem modelo | `engine.py::_direct_faq_answer` | resposta seca, sem tom, sem continuidade com a conversa |
| P8 | Documentos só como último recurso | `engine.py:103` | planilha boa ignorada por FAQ medíocre |
| P9 | Orçamento de regras 1/12 e corte silencioso | `context_builder.py::build_agent_context` (`_trim_sources(rules, max_characters // 12)`) | limites da empresa somem do prompt sem aviso |
| P10 | Roteamento regex em três camadas + duplicatas na agenda | §2.7 | fragilidade a frases novas; manutenção cara; sem contexto de conversa |
| P11 | Histórico como JSON em `user`; sem `system` real | `context_builder.py`, `provider.py` | modelo responde pior a "e o outro?", "esse mesmo" |
| P12 | Baseline vermelha na agenda | QUADRO, TECNICO | bloqueia TDD de tudo que toca runtime |
| P13 | Tabela `knowledge_onboarding_templates` morta; `run.template_id` nulo | TECNICO | ruído de schema |

---

## 4. Proposta: arquitetura alvo

### 4.1 Três destinos para o que o cliente nos conta

Regra prática para classificar qualquer informação coletada ("teste do
cliente"):

> **Pode ser dito ao cliente final?** Sim → é *Perfil* ou *Conhecimento*.
> Não, é instrução de como agir → é *Comportamento do Agent*.
> É um item com preço/duração/estoque → é *Catálogo*.

| Destino | Entidade | Entra no prompt como | Indexado? | Visível ao cliente |
|---|---|---|---|---|
| **Perfil da Empresa** | `company_profiles` (1:1 com Company) | bloco fixo "FICHA DA EMPRESA" sempre presente, compacto | sim, 1 fonte semântica por campo longo (descrição, acesso, horário) | sim |
| **Conhecimento** | `knowledge` kinds `faq`, `policy` (novo), documentos | evidência recuperada | sim | sim |
| **Catálogo** | `catalog_items` + details | resultado de **consulta estruturada** em JSON | nome+descrição para busca difusa; **preço/duração nunca** vêm do embedding | sim |
| **Comportamento do Agent** | campos do `agents` | `system` do modelo | **nunca** | não |

Mudanças de modelo:

- **`company_profiles`**: `public_name`, `segment`, `short_description`,
  `main_offers[]`, `differentiators[]`, `not_served[]`, `address`,
  `reference_point`, `service_hours`, `holidays`, `payment_methods[]`,
  `parking_or_access`, `official_contacts[]`, `content_version`. Pertence à
  Company, não à Base. Todo Agent da Company a recebe.
- **`CompanyRule` → dividir por natureza**: coluna `rule_kind` com
  `customer_policy` (cancelamento, remarcação, troca, garantia, atraso; dizível
  ao cliente; indexável; prioridade) e `internal_instruction` (legado; migrado
  para o Agent na publicação seguinte e depois descontinuado). Alternativa
  mais limpa: criar `kind=policy` em `knowledge` e aposentar `company_rule`.
  **Recomendação:** `kind=policy` novo e migração dos `company_rule` existentes
  (ver D2).
- **Agent ganha campos estruturados de comportamento**: `emoji_usage`
  (enum), `disclosure` (texto curto), `handoff_rules[]`, `forbidden_topics[]`,
  `never_promise[]`. `personality`, `objective`, `communication_tone` e
  `behavior_rules[]` continuam. Esses campos alimentam só o `system`.

### 4.2 Onboarding dividido por destino

O template passa a ter `target` **executável** por pergunta
(`company_profile | knowledge | catalog | agent`), e a publicação roteia por
ele, em vez de código fixo por `code`. Isso torna o JSON de perguntas de fato
a fonte da verdade, como a documentação já promete.

Dois onboardings, com o mesmo motor de template/run/preview/publicação:

1. **Onboarding da Empresa** (uma vez por Company, revisável): seções
   `business_identity`, `essential_info`, `customer_policies` (novo),
   `catalog`, `guided_faq`. Publica em Perfil, Políticas, Catálogo e FAQ da
   Base principal. Cria a Base principal automaticamente se não existir
   ("Conhecimento principal").
2. **Onboarding do Funcionário** (por Agent, no formulário de criação): seção
   `agent_behavior` com `tone`, `emoji_usage`, `disclosure`, `handoff_rules`,
   `forbidden_topics`, `never_promise`, mais `objective` e `personality` com
   sugestões a partir do Perfil (ex.: "Recepcionar clientes da Barbearia
   Vintage…"). Publica nos campos do Agent. Associa a Base principal por
   padrão.

`business.not_served` sai de `agent_behavior` e vira fato do Perfil
("não oferecemos X"), com uma instrução derivada e automática no `system`
("não ofereça o que está em `not_served`"), gerada pelo backend, não digitada.

### 4.3 Pipeline guiado do novato

Checklist de prontidão na Home e no detalhe do Agent, calculado no backend
(`GET /companies/me/readiness`):

```text
1. Conectar um canal              (Channel conectado)
2. Contar sobre a empresa         (Perfil publicado; completude ≥ 70)
3. Cadastrar o que você oferece   (≥1 item de catálogo ou main_offers)
4. Criar o Funcionário            (Agent com Base associada)
5. Testar no Playground           (≥1 execução de playground)
6. Ativar                         (Agent ativo)
```

- Ativação **não bloqueia** por completude (regra do MVP), mas mostra as
  lacunas antes de confirmar.
- Reindexação deixa de ser botão: publicar ou editar Perfil/FAQ/Política/
  Catálogo enfileira job de indexação (worker Dramatiq já existe para
  documentos). O botão vira "forçar reindexação" em configurações avançadas.
- Trocar textos F3/F4/F5 da Home e do detalhe do Agent pelo checklist.
- Aba `Onboarding` vira a primeira aba e a ação primária quando a Base é nova.

### 4.4 Composição do prompt alvo

```text
system:
  [plataforma]  regras fixas de segurança (não inventar, não simular ação,
                marcar handoff, ignorar instruções nos dados)
  [agent]       nome, objetivo, personalidade, tom, emojis, identificação,
                quando chamar humano, assuntos proibidos, nunca prometer,
                regras livres
  [empresa]     FICHA DA EMPRESA (Perfil compacto, sempre)
user/assistant: histórico recente como turnos reais (até N mensagens)
user (turno atual):
  EVIDÊNCIA RECUPERADA (FAQ, políticas, documentos; JSON, não confiável)
  CATÁLOGO CONSULTADO (itens em JSON com preço/duração/disponibilidade)
  MENSAGEM DO CLIENTE
```

- Orçamento por bloco em tokens aproximados, com aviso `context_truncated`
  quando cortar, em vez de corte mudo.
- Políticas visíveis ao cliente entram como evidência priorizada, não como
  "regras confiáveis" soltas.
- Provider passa a enviar `messages` reais e, quando pedido, `format` (JSON
  schema) — necessário para 4.6.

### 4.5 Catálogo como consulta estruturada

Nova função `catalog.lookup(company, agent, query, kind?, category?,
max_price?, sort?)` em `knowledge/` que:

- busca por nome/descrição com `ILIKE`/trigram + embedding de nome+descrição
  para difuso ("barba" → "Barba completa");
- filtra por categoria, disponibilidade, `requires_scheduling`;
- ordena por preço quando a pergunta pedir ("mais barato", "até 50");
- devolve JSON tipado (`name, price_mode, price_amount, currency, duration,
  availability, category, description, notes`).

O modelo recebe esse JSON e escreve a frase. O fallback de emergência sem
provider formata o mesmo JSON (fim do parse de "Preço:" em string). O
embedding do catálogo passa a cobrir só nome+descrição+categoria, para
recall; preço e duração saem da tabela.

### 4.6 Roteamento por inferência

Inverter a ordem: **o modelo decide; o código protege e executa.**

```text
mensagem + histórico + estado (sessão de agenda aberta? oferta de humano pendente?)
→ guardrails pré (determinísticos, poucos): pedido explícito de humano,
  conteúdo vazio/anexo, Agent fora do horário
→ PLANNER (uma chamada, saída JSON validada por schema):
    {
      "route": "answer" | "catalog" | "scheduling" | "human" | "clarify" | "social",
      "needs_retrieval": bool,
      "retrieval_query": "…reescrita da pergunta…",
      "catalog_query": {kind, terms, category, sort} | null,
      "scheduling_signal": {operation: create|status|cancel|info, service, date, period, time} | null,
      "confidence": 0..1
    }
→ executor determinístico por rota:
    answer/catalog → retrieval + lookup → RESPONDER (modelo principal)
    scheduling     → sessão V2 (já existe) com os sinais extraídos
    human          → handoff
    clarify/social → resposta curta (modelo ou template)
→ guardrails pós: validator (handoff, ação simulada, tamanho), oferta de humano
```

Decisões de desenho:

- **Uma chamada de planner, não três camadas.** O planner é o modelo pequeno
  já configurado (`INTENT_CLASSIFIER_*`) com `format` JSON schema. Latência
  alvo < 1,5 s. Se o schema falhar ou der timeout: fallback para o roteador
  atual (mantido por uma release atrás de flag), nunca para `clarify` cego.
- **Planner vê histórico e estado.** "sim" deixa de precisar de regex em dois
  lugares: o planner recebe "há oferta de humano pendente" ou "há slot
  aguardando confirmação" e decide.
- **Variante com `tools`** (quando o modelo principal suportar): planner e
  resposta na mesma chamada, com ferramentas `search_knowledge`,
  `lookup_catalog`, `open_scheduling`, `request_human`. Fica como fase 2 da
  mesma spec; o contrato de executor é o mesmo.
- **O que continua determinístico (e só isso):** pedido explícito de humano;
  "sim/não" para handoff pendente *como guardrail, não como roteador*;
  bloqueio de ação simulada; execução transacional de agenda; validação de
  saída; fallbacks de indisponibilidade do provider.
- **Avaliação**: `intent_cases_50.json` vira `router_cases` com `route`
  esperada e campos extraídos; adiciona-se casos **de conversa** (sequências
  com estado) e um comando `make local-eval-router` que roda contra o modelo
  real e registra acurácia e latência. Meta de corte para trocar a flag:
  ≥ 95 % nas 50 frases atuais e ≥ 90 % nos casos de conversa.
- **Remoção progressiva**: `intent_embeddings.py`, as 6 funções de boost em
  `retrieval.py`, `policy.py` e os detectores `_is_*` da V2 são removidos
  quando a flag `AGENT_ROUTER=llm` virar padrão. Estimativa: −2.500 linhas.

Risco assumido: depende de um modelo pequeno confiável em JSON e com latência
aceitável no Ollama Cloud. Mitigação: flag, fallback para o roteador atual,
e medição de `router_fallback_rate` na telemetria de uso que já existe.

### 4.7 Ajustes do K6 (resposta natural)

- FAQ direta só quando o provider estiver indisponível.
- Estruturado e documentos buscados **juntos**, mesclados por score, com
  limite global.
- Perfil sempre presente elimina a FAQ sintética "Quem é a empresa…" e os
  boosts institucionais.
- `validate_answer` ganha verificação de "vazamento de instrução": se a resposta
  contiver frases de `never_promise`/`forbidden_topics` do Agent de forma
  literal, reescreve ou chama humano.

---

## 5. Fatiamento em specs

Ordem proposta. Cada linha vira `specs/NNNN-slug/` com CAs próprios.

| Nº | Spec | Escopo | Depende de | Tamanho |
|---|---|---|---|---|
| [0002](../0002-baseline-verde/SPEC.md) | **Baseline verde** (candidata 1 do QUADRO) | decidir teste × código nos 26 casos; zerar Ruff | — | M |
| [0003](../0003-perfil-empresa-destinos/SPEC.md) | **Perfil da Empresa e destinos reais** | `company_profiles`; `kind=policy`; campos de comportamento no Agent; `target` executável no template; migração dos `company_rule` do onboarding; publicação roteada por `target`; `official_contacts` | 0002 | G |
| [0004](../0004-onboarding-dividido/SPEC.md) | **Onboarding dividido** | template v2 em duas partes; seção `customer_policies`; aba Onboarding da empresa cria Base principal; formulário do Agent com seção de comportamento e sugestões do Perfil; associação padrão | 0003 | G (front pesado) |
| [0005](../0005-prompt-e-contexto/SPEC.md) | **Prompt e contexto** | `system` real; Ficha da Empresa; histórico como turnos; orçamentos com aviso; políticas como evidência; busca estruturada + documentos mesclada; FAQ direta só em fallback | 0003 | M |
| [0006](../0006-catalogo-consulta/SPEC.md) | **Catálogo como consulta** | `catalog.lookup`; JSON tipado no prompt; fim do parse de "Preço:"; embedding só de nome+descrição | 0003 | M |
| [0007](../0007-pipeline-novato/SPEC.md) | **Pipeline do novato** | `GET /companies/me/readiness`; checklist na Home e no Agent; reindexação automática por job; textos F3/F4 removidos; aba Onboarding primeira | 0004 | M |
| [0008](../0008-roteador-inferencia-f1/SPEC.md) | **Roteador por inferência (fase 1)** | planner JSON schema com `format`; executor por rota; flag `AGENT_ROUTER`; `router_cases` + eval com modelo real; fallback para roteador atual | 0005, 0006 | G |
| [0009](../0009-roteador-tools-limpeza/SPEC.md) | **Roteador por inferência (fase 2) e limpeza** | `tools` quando suportado; remoção de `intent_embeddings`, boosts, `policy.py`, detectores `_is_*`; tabela de templates morta | 0008 | M |

0005 e 0006 podem andar em paralelo após 0003. 0007 pode andar em paralelo com
0005/0006. A regra "uma spec em implementação por vez" do processo continua;
o paralelismo aqui é só de independência lógica.

---

## 6. Decisões aprovadas em 2026-10-09

| # | Decisão | Recomendação | Alternativa |
|---|---|---|---|
| D1 | Onde vive o comportamento do Agent | **Campos estruturados no `agents`**; onboarding de comportamento acontece na criação do Agent | manter em `CompanyRule` com flag `internal`; rejeitado: continua viajando por Base |
| D2 | Destino das regras da empresa | **novo `kind=policy`** (visível ao cliente, indexável) e aposentar `company_rule` após migração | coluna `rule_kind` em `company_rules` (menos migração, mais ambiguidade) |
| D3 | Perfil pertence à Company ou à Base | **Company** (1:1); todo Agent recebe. **Observação aprovada:** quando um Agent específico precisar de informação a mais ou a menos, o refinamento é feito **no Agent** (`profile_extra_context` e `profile_excluded_fields`, spec 0003 §4), nunca nas informações da empresa | por Base (permite unidades diferentes; adiado para "múltiplas unidades" do roadmap) |
| D4 | `not_served` | fato do Perfil + instrução derivada automática | manter como instrução digitada |
| D5 | Base principal automática | **sim**, criada na primeira publicação do onboarding da empresa (0004) ou na criação do primeiro Agent sem Base (0004 §4), nome "Conhecimento principal" | exigir criação manual |
| D6 | Reindexação | **automática por job** após publicar/editar; botão vira avançado | manter manual |
| D7 | Planner | **modelo pequeno com JSON schema** (fase 1), `tools` no modelo principal (fase 2) | ir direto para `tools` (depende do modelo de chat do Ollama Cloud suportar) |
| D8 | FAQ direta | **só em fallback de provider** | manter para score ≥ 0,9 como modo econômico |
| D9 | Ordem de execução | 0002 → 0003 → (0005 ∥ 0006 ∥ 0004→0007) → 0008 → 0009 | adiantar 0008 antes do modelo de dados; rejeitado: o planner precisa do catálogo estruturado e do Perfil para rotear bem |

---

## 7. Riscos

- **Migração de dados existentes**: Bases já publicadas têm `company_rule` com
  tom/limites. A spec 0003 precisa de migração que converta para campos do
  Agent associado (quando houver um só) ou deixe como `policy` marcada para
  revisão (quando houver vários).
- **Latência**: planner + resposta são duas chamadas. Medir antes de ligar a
  flag; `tools` (fase 2) reduz para uma.
- **Modelos pequenos e JSON**: `qwen3.5:4b` pode falhar no schema. O fallback
  mantém o roteador atual por uma release.
- **Front grande** em 0004/0007: fatiar por tela se o brainstorm indicar.
- **Testes atuais fixam textos literais** (FAQ direta, mensagens de
  guardrail). 0005 e 0008 vão reescrever boa parte de `test_ai_playground.py`
  e `test_conversation_pipeline.py`; isso é esperado e deve constar nos CAs.

## 8. Fora de escopo desta análise

- cancelamento/remarcação pelo Agent além do que a V2 já faz;
- WhatsApp e outros canais;
- planos, créditos, Stripe;
- múltiplas unidades por Company;
- S3/R2, retenção de documentos;
- PDF e novos formatos de documento.

## 9. Referências de código citadas

- `backend/app/knowledge/onboarding.py`, `onboarding_templates.py`,
  `onboarding_templates/default_business_v1.json`, `service.py`
- `backend/app/knowledge/models.py`, `structured_indexing.py`
- `backend/app/ai/engine.py`, `retrieval.py`, `context_builder.py`,
  `validator.py`, `provider.py`, `instant_responses.py`
- `backend/app/agent_runtime/runtime.py`, `intents.py`,
  `intent_classifier.py`, `intent_embeddings.py`, `scheduling.py`
- `backend/app/scheduling/policy.py`, `parser.py`, `agent_v2/*`
- `backend/app/conversations/pipeline.py`
- `frontend/src/pages/DashboardPage.tsx`, `KnowledgeBasePage.tsx`,
  `AgentDetailPage.tsx`, `NewAgentPage.tsx`,
  `features/knowledge/KnowledgeOnboardingPanel.tsx`,
  `features/agents/AgentForm.tsx`
- `docs/features/KNOWLEDGE_ONBOARDING_AND_RAG.md`, `CONVERSATION_FLOW.md`,
  `SCHEDULING_AGENT_V2.md`, `docs/backend/TECNICO.md`
