# GuildBox — Knowledge Onboarding e RAG natural

Este documento registra a evolução planejada da área de Conhecimento do
GuildBox. A ideia central é simples: o cliente não deveria precisar chegar com
PDF perfeito, FAQ pronto ou documentação organizada para ter um Funcionário
Virtual útil.

Micro e médias empresas normalmente chegam com informação espalhada: parte em
planilhas, parte em mensagens, parte na cabeça do dono. O GuildBox precisa
transformar isso em conhecimento confiável, consultável e fácil de manter.

## Estado após a spec 0003 (2026-10-27)

A separação em três destinos está implementada; partes deste documento que
falam de `company_rule`, de FAQ sintética de identidade e de `destinations`
descritivo ficaram superadas:

- **Perfil da Empresa** (`company_profiles`) guarda identidade e informações
  essenciais; é da Company, não de uma Base, e chega a todos os Agents.
- **Políticas** (`kind=policy`, tabela `customer_policies`) substituem as
  Regras da Empresa: são textos dizíveis ao cliente, com categoria
  (cancelamento, reagendamento, trocas, garantia, atraso, pagamento, outra).
  `company_rule` e as rotas `/rules` deixaram de existir.
- **Comportamento do Agent** (tom, emojis, identificação, quando chamar
  humano, assuntos proibidos, nunca prometer) vive no próprio Agent;
  refinamento do Perfil por Agent também (`profile_extra_context`,
  `profile_excluded_fields`).
- **Template v2** (`default_business_v2.json`): cada pergunta tem `target`
  executável e cada seção um `scope`. Preview e publicação seguem esses
  destinos; não há mais FAQ sintética. Comportamento não é publicado pelo
  run: fica pendente (`agent_behavior_pending`) para o formulário do Agent.
- **Base principal** (`is_primary`): onde o Perfil é indexado (até quatro
  fontes `company_profile`).
- A migration de dados converteu regras em políticas ou comportamento do
  Agent e as FAQs sintéticas em Perfil.

Contrato em `docs/API.md` §4, §6 e §7; desenho em
`docs/planning/specs/0003-perfil-empresa-destinos/SPEC.md`.

## Decisão de produto

O conhecimento principal do Agent deve nascer de um onboarding guiado, não apenas
de upload manual de documentos.

O upload continua existindo, mas como camada complementar. A base principal deve
ser construída com perguntas orientadas pelo próprio GuildBox, preenchendo FAQ,
regras, perfil da empresa, serviços, produtos e documentos internos de forma
organizada.

```text
Cliente responde onboarding
→ GuildBox normaliza e estrutura
→ gera FAQ/Regras/Catálogo/Perfil
→ indexa o que deve ser semântico
→ Agent recupera fontes relevantes
→ modelo escreve uma resposta natural
```

## Por que mudar a abordagem atual?

No MVP, FAQ, Regras, Produtos e Serviços nasceram como conhecimento estruturado
com busca lexical. Documentos eram a principal camada vetorial.

Isso funcionou para validar o fluxo, mas gera dois problemas:

1. **Resposta seca demais**

   Quando uma FAQ forte resolve diretamente, a resposta pode sair exatamente
   como foi cadastrada. Isso é barato, mas nem sempre soa como uma conversa
   natural com cliente.

2. **Dependência de cadastro perfeito**

   Se a empresa não escreve FAQ, regras ou documentos no formato ideal, o Agent
   fica frágil em perguntas abertas como “me fala mais sobre vocês”, “como
   funciona?” ou “vocês atendem esse tipo de caso?”.

A evolução desejada é: manter dados estruturados para controle, mas permitir que
o modelo escreva melhor a resposta final a partir de fontes já filtradas.

## Princípio arquitetural

O GuildBox deve ser híbrido:

- determinístico quando a ação tem risco, custo desnecessário ou resposta óbvia;
- semântico quando a pergunta depende de linguagem natural;
- transacional apenas em módulos próprios, como agenda;
- seguro quando falta evidência.

Determinístico não deve ser sinônimo de “responder tudo no braço”. Ele deve
ficar para guardrails e atalhos confiáveis.

## Camadas de conhecimento

| Camada | Fonte | Forma no banco | Busca | Uso pelo Agent |
| --- | --- | --- | --- | --- |
| Perfil da empresa | Onboarding | estruturado + texto indexável | lexical/semântica | contexto institucional |
| FAQ | Onboarding/manual | pergunta/resposta | semântica + lexical | dúvidas comuns |
| Regras/políticas | Onboarding/manual | regra categorizada | semântica + prioridade | limites e segurança |
| Serviços | CSV/manual/onboarding | catálogo estruturado | lexical/semântica | respostas e agenda futura |
| Produtos | CSV/manual/onboarding | catálogo estruturado | lexical/semântica | respostas comerciais |
| Documentos extras | upload limitado | chunks | vetorial | complemento |

“RAG” aqui deve ser entendido em sentido amplo: recuperar fontes confiáveis e
entregá-las ao modelo. Nem toda fonte precisa nascer como documento solto.

## Índice semântico estruturado

FAQ, Regras, Produtos e Serviços agora podem ser transformados em embeddings
sem virar documento. Esse índice vive na tabela
`structured_knowledge_embeddings` e é recriado sob demanda.

No desenvolvimento local:

```bash
make local-index-structured-knowledge-demo
```

Para escolher a base:

```bash
make local-index-structured-knowledge-demo ARGS="--base Geral"
```

O endpoint equivalente é:

```http
POST /api/v1/knowledge/bases/{knowledge_base_id}/structured-index
```

Por enquanto a indexação é manual. Isso é intencional: ainda estamos calibrando
o comportamento do Agent e fica mais fácil saber quando a base foi reindexada.
A página da Base já exibe um aviso quando `structured_index_status` está
`pending` ou `failed`, com botão para o Owner reindexar pela interface.

Campos de controle retornados pela API da Base:

- `structured_index_status`: `pending`, `ready` ou `failed`;
- `structured_index_version`: versão de conteúdo que já foi indexada;
- `structured_indexed_at`: última indexação bem-sucedida.

Quando FAQ, Regras, Produtos ou Serviços mudam, a Base volta para `pending`.
Futuramente esse passo pode virar job automático depois de publicar/editar
conhecimento.

## Onboarding de conhecimento

O onboarding deve funcionar como um formulário interno do GuildBox, com campos
curtos e orientados. A decisão vigente é não depender de Google Forms: a coleta,
preview e publicação devem acontecer dentro da própria plataforma.

## K2 — Schema de onboarding

O onboarding não deve substituir as tabelas atuais de conhecimento. Ele deve ser
uma camada de coleta, versionamento e publicação.

Modelo mental:

```text
KnowledgeOnboardingRun
  ├─ respostas versionadas do formulário
  ├─ rascunho gerado pelo GuildBox
  └─ publicação em KnowledgeBase
       ├─ CompanyRule
       ├─ FrequentlyAskedQuestion
       ├─ ProductDetails
       ├─ ServiceDetails
       └─ fontes semânticas futuras
```

### Entidades propostas

#### `knowledge_onboarding_templates`

Define um formulário versionado pelo produto.

Campos sugeridos:

- `id`;
- `code`, exemplo: `default_business_v1`;
- `version`, inteiro;
- `title`;
- `description`;
- `status`: `draft`, `active`, `archived`;
- `schema`: JSONB com seções, perguntas, validações e destinos;
- `created_at`, `updated_at`.

Observação: o template é global do produto, não pertence à Company. Assim o
GuildBox consegue evoluir perguntas sem quebrar respostas antigas.

#### `knowledge_onboarding_runs`

Representa uma execução do onboarding por Company.

Campos sugeridos:

- `id`;
- `company_id`;
- `knowledge_base_id`, opcional enquanto rascunho;
- `template_id`;
- `template_version`;
- `status`: `draft`, `ready_to_publish`, `published`, `archived`;
- `completion_score`, inteiro de 0 a 100;
- `answers`: JSONB com respostas normalizadas;
- `generated_preview`: JSONB com o que será publicado;
- `published_at`;
- `published_by_user_id`;
- `created_at`, `updated_at`.

Regra: uma Company pode ter vários runs históricos, mas apenas um rascunho ativo
por template/base.

#### `knowledge_onboarding_publications`

Registra o que foi criado ou atualizado a partir de um run.

Campos sugeridos:

- `id`;
- `company_id`;
- `run_id`;
- `knowledge_base_id`;
- `target_kind`: `company_rule`, `faq`, `product`, `service`,
  `semantic_source`;
- `target_id`, apontando para `knowledge.id` ou para fonte semântica futura;
- `source_question_code`;
- `action`: `created`, `updated`, `archived`, `skipped`;
- `created_at`.

Isso permite auditoria e rollback lógico: se o cliente republicar o onboarding,
o sistema sabe quais itens vieram dali.

### Estrutura de pergunta

Cada pergunta no template deve ter um `code` estável, mesmo que o texto mude.

Exemplo:

```json
{
  "code": "business.public_name",
  "section": "business_identity",
  "label": "Qual é o nome público da empresa?",
  "type": "short_text",
  "required": true,
  "max_length": 120,
  "destination": [
    {
      "target": "company_profile",
      "field": "public_name"
    },
    {
      "target": "semantic_source",
      "kind": "business_profile"
    }
  ]
}
```

Tipos iniciais recomendados:

- `short_text`;
- `long_text`;
- `single_select`;
- `multi_select`;
- `boolean`;
- `money`;
- `time_range`;
- `list`;
- `catalog_list`.

Evitar campo livre gigante como padrão. Campo livre existe, mas sempre com
orientação e limite, para não virar prompt bagunçado.

### Destinos de publicação

Cada resposta pode alimentar um ou mais destinos.

| Destino | Quando usar | Exemplo |
| --- | --- | --- |
| `company_profile` | identidade e descrição geral | nome público, nicho, diferencial |
| `faq` | pergunta comum com resposta objetiva | endereço, horário, pagamento |
| ~~`company_rule`~~ | superado pela 0003: política dizível → `policy`; instrução de atendimento → comportamento do Agent | — |
| `product` | item vendável | pomada, shampoo, plano |
| `service` | serviço prestado | corte, consulta, avaliação |
| `semantic_source` | texto indexável para resposta natural | “sobre a empresa”, “como atendemos” |

O mesmo dado pode ir para campo estruturado e fonte semântica. Exemplo: horário
de atendimento pode virar FAQ e também uma fonte semântica institucional.

### Blocos mínimos do template padrão

O template inicial `default_business_v1` deve ter os blocos abaixo.

#### `business_identity`

Perguntas:

- `business.public_name`;
- `business.segment`;
- `business.short_description`;
- `business.main_offers`;
- `business.differentiators`;
- `business.not_served`;

Publicação:

- perfil institucional;
- FAQ “Quem é a empresa?”;
- FAQ “O que a empresa oferece?”;
- fonte semântica `business_profile`.

#### `essential_info`

Perguntas:

- `business.address`;
- `business.reference_point`;
- `business.service_hours`;
- `business.holidays`;
- `business.payment_methods`;
- `business.parking_or_access`;
- `business.official_contacts`.

Publicação:

- FAQs objetivas;
- fonte semântica `business_essential_info`.

#### `agent_behavior`

Perguntas:

- `agent.tone`;
- `agent.emoji_usage`;
- `agent.disclosure`;
- `agent.handoff_rules`;
- `agent.never_promise`;
- `agent.forbidden_topics`.

Publicação:

- regras de atendimento;
- metadados futuros do Agent;
- guardrails quando a regra for crítica.

#### `services_catalog`

Perguntas em lista:

- `service.name`;
- `service.category`;
- `service.description`;
- `service.price_mode`;
- `service.price_amount`;
- `service.duration_minutes`;
- `service.requires_scheduling`;
- `service.notes`;
- `service.handoff_when`.

Publicação:

- `Knowledge(kind=service)`;
- `CatalogItem`;
- `ServiceDetails`;
- fonte semântica por serviço.

#### `products_catalog`

Perguntas em lista:

- `product.name`;
- `product.category`;
- `product.description`;
- `product.price_mode`;
- `product.price_amount`;
- `product.availability`;
- `product.sku`;
- `product.unit`;
- `product.notes`.

Publicação:

- `Knowledge(kind=product)`;
- `CatalogItem`;
- `ProductDetails`;
- fonte semântica por produto.

#### `guided_faq`

Perguntas:

- `faq.common_questions`;
- `faq.human_escalation_questions`;
- `faq.sensitive_answers`;
- `faq.existing_standard_replies`.

Publicação:

- FAQs;
- regras quando a resposta indicar limite/política;
- fontes semânticas.

### Status e ciclo de vida

```text
draft → ready_to_publish → published
                  ↘ archived
```

- `draft`: cliente ainda está respondendo;
- `ready_to_publish`: validações mínimas passaram e preview pode ser exibido;
- `published`: conteúdo foi criado/atualizado na Knowledge Base;
- `archived`: run antigo preservado para auditoria.

Publicar deve incrementar `knowledge_bases.content_version`.

### Preview antes de publicar

Antes de gravar em FAQ/Regras/Catálogo, a interface deve mostrar:

- itens que serão criados;
- itens que serão atualizados;
- itens que serão ignorados por falta de informação;
- alertas de lacuna, como “sem endereço”, “sem horário”, “sem serviços”.

O cliente não precisa ver “embedding” ou “chunk”. Ele vê “Conhecimento que será
publicado”.

### Completude mínima

Para ativar um Agent em canal real, o GuildBox pode sugerir, sem bloquear no MVP,
uma completude mínima.

Checklist sugerido:

- nome público;
- segmento;
- descrição curta;
- o que oferece;
- endereço ou área de atendimento;
- horário;
- formas de pagamento;
- pelo menos 3 FAQs;
- pelo menos 1 regra de handoff;
- pelo menos 1 serviço/produto ou explicação clara de oferta.

Resultado:

```text
0–39  incompleto
40–69 utilizável para testes
70–89 bom para atendimento assistido
90–100 pronto para atendimento real
```

No MVP, isso deve ser orientação visual, não bloqueio comercial.

### Idempotência de publicação

Para evitar duplicar FAQ e catálogo a cada publicação:

- todo item gerado deve carregar metadado de origem no run/publication;
- republicar deve atualizar itens já criados pelo mesmo `source_question_code`;
- itens editados manualmente pelo cliente exigem cuidado: o sistema pode marcar
  como “alterado manualmente” e pedir confirmação antes de sobrescrever.

### Relação com embeddings

K2 define o que será publicável. A geração real de embeddings das fontes
estruturadas fica para K4.

Mesmo assim, cada destino já deve informar se no futuro vira fonte semântica:

```json
{
  "target": "faq",
  "semantic_index": true,
  "semantic_kind": "faq"
}
```

Isso evita desenhar o formulário de um jeito que depois não conversa com a busca.

## Detalhamento de produto dos blocos do onboarding

Os blocos abaixo descrevem a intenção de produto por trás do template. O schema
K2 acima define os códigos e destinos mínimos; esta seção explica por que cada
grupo existe e como deve orientar a experiência do cliente.

### Bloco 1 — Identidade da empresa

Objetivo: permitir que o Agent responda perguntas abertas sobre a empresa.

Perguntas sugeridas:

- Qual é o nome público da empresa?
- Qual é o segmento/nicho?
- Como você explicaria a empresa para um cliente novo?
- Quais são os principais serviços ou produtos?
- Qual é o diferencial da empresa?
- Que tipo de cliente vocês atendem melhor?
- Existe algo que vocês não atendem ou não fazem?

Destino:

- perfil institucional;
- FAQ base;
- chunks semânticos de apresentação.

### Bloco 2 — Informações essenciais

Objetivo: cobrir perguntas que quase todo cliente faz.

Perguntas sugeridas:

- Qual é o endereço?
- Existe ponto de referência?
- Quais são os horários de atendimento?
- Atendem feriados?
- Quais formas de pagamento aceitam?
- Há estacionamento, entrega, atendimento online ou atendimento domiciliar?
- Quais canais oficiais de contato?

Destino:

- FAQ;
- fontes semânticas curtas;
- possíveis campos estruturados de Company no futuro.

### Bloco 3 — Tom e comportamento do Agent

Objetivo: definir como o Funcionário Virtual fala sem virar prompt livre demais.

Perguntas sugeridas:

- O Agent deve falar de forma mais formal, neutra ou descontraída?
- Pode usar emojis?
- Deve se identificar como assistente virtual?
- Quando deve chamar atendimento humano?
- O que ele nunca pode prometer?
- Há palavras, assuntos ou posturas que deve evitar?

Destino:

- regras de atendimento;
- system/contexto controlado do Agent;
- guardrails de handoff.

### Bloco 4 — Serviços

Objetivo: criar catálogo consultável sem exigir documentação.

Campos sugeridos:

- nome do serviço;
- categoria;
- descrição curta;
- preço ou faixa de preço;
- duração aproximada, se fizer sentido;
- requisitos/observações;
- se é agendável;
- quando chamar humano sobre esse serviço.

Destino:

- catálogo estruturado;
- fonte semântica do serviço;
- módulo de agenda, somente quando habilitado.

### Bloco 5 — Produtos

Objetivo: responder perguntas comerciais simples.

Campos sugeridos:

- nome do produto;
- categoria;
- descrição curta;
- preço;
- disponibilidade;
- indicação de uso;
- restrições/observações.

Destino:

- catálogo estruturado;
- fonte semântica de produto.

### Bloco 6 — Perguntas frequentes guiadas

Objetivo: capturar conhecimento prático que normalmente não está documentado.

Sugestões:

- Quais perguntas os clientes mais fazem?
- Quais dúvidas costumam gerar atendimento humano?
- Quais informações precisam ser respondidas com cuidado?
- Existem políticas de troca, garantia, atraso, cancelamento, reembolso ou
  remarcação?
- Existe alguma resposta padrão que vocês já usam no WhatsApp/Instagram?

Destino:

- FAQ;
- regras/políticas;
- documentos internos gerados pelo GuildBox.

### Bloco 7 — Arquivos extras

Objetivo: permitir complemento sem transformar upload no caminho principal.

Formatos recomendados no MVP:

- CSV;
- XLSX;
- TXT/Markdown simples, quando suportado;
- PDF somente após validação de necessidade e tratamento adequado.

Destino:

- documentos vetoriais complementares;
- nunca como instrução de sistema direta.

## O que vira embedding?

Deve virar fonte semântica:

- respostas de FAQ;
- políticas e regras em linguagem natural;
- descrição da empresa;
- descrição de serviços e produtos;
- observações úteis;
- documentos extras processados.

Não precisa virar embedding, ou deve ser tratado com cuidado:

- IDs internos;
- flags de plano;
- segredos;
- dados pessoais sensíveis;
- disponibilidade real de agenda;
- estados transacionais, como reserva confirmada, cancelada ou pendente.

Agenda e disponibilidade real não são conhecimento estático. Elas pertencem ao
Scheduling Core/Agent e precisam ser consultadas no momento da conversa.

## Como a resposta deve ser montada

**K6 implementado (spec 0005, 2026-10-27):** o modelo sempre escreve a
resposta quando há provedor (FAQ literal só como fallback de provedor
indisponível); o `system` leva a Ficha da Empresa; políticas são evidência;
documentos entram sempre na busca. Detalhes em
[CONVERSATION_FLOW.md](CONVERSATION_FLOW.md#busca-de-conhecimento-no-ai-engine).

Fluxo desejado para perguntas gerais:

```text
mensagem do cliente
→ intenção social/operacional mínima
→ retrieval em fontes estruturadas e semânticas
→ ranking por tipo de fonte e intenção
→ prompt com fontes filtradas
→ modelo principal escreve resposta natural
→ validação de segurança
→ resposta ao cliente
```

Exemplo:

```text
Cliente: "Vocês têm estacionamento?"
Fonte recuperada: "Temos duas vagas rotativas na frente da loja e convênio..."
Resposta final:
"Temos sim 😊 Há duas vagas rotativas na frente da loja e também temos convênio
com um estacionamento na rua lateral, com 30% de desconto para clientes."
```

O objetivo é evitar tanto o extremo seco quanto o extremo solto:

- não copiar mecanicamente a FAQ quando a fala ficaria ruim;
- não deixar o modelo inventar além da fonte.

## O que continua determinístico

Determinístico deve permanecer em casos como:

- cumprimento simples;
- agradecimento simples;
- despedida simples;
- pedido explícito de humano;
- recusa de handoff humano;
- proteção contra simular agendamento, pagamento, cancelamento ou ação real;
- bloqueios de segurança;
- fallback técnico quando o provedor de IA está indisponível e existe resposta
  curta segura.

Perguntas de negócio, preço, endereço, horário e políticas devem tender a usar
retrieval + modelo quando houver fonte suficiente, para melhorar naturalidade.

## Tabs atuais e evolução desejada

### FAQ

Hoje: pergunta/resposta estruturada.

Evolução:

- continuar editável;
- cada item pode gerar fonte semântica;
- resposta direta só deve ser fallback ou modo econômico controlado;
- o padrão desejado é entregar a FAQ como fonte para o modelo reescrever.

### Regras (substituídas por Políticas na 0003)

Hoje: a aba se chama Políticas e guarda textos dizíveis ao cliente, com
categoria. Instruções de atendimento (tom, limites, quando chamar humano)
passaram para o formulário do Agent.

Evolução anterior à 0003, mantida como registro:

- separar regra de atendimento, política comercial e restrição operacional;
- indexar como fonte com prioridade;
- não transformar qualquer regra em system prompt livre;
- regras críticas podem virar guardrails determinísticos.

### Produtos

Hoje: catálogo estruturado.

Evolução:

- manter campos estruturados para preço/disponibilidade;
- gerar fonte textual indexável com nome, descrição, preço e observações;
- ranking deve priorizar produto quando a pergunta for sobre preço, valor,
  disponibilidade ou indicação.

### Serviços

Hoje: catálogo estruturado e integração com agenda quando agendável.

Evolução:

- manter campos estruturados para futuras ações;
- gerar fonte textual indexável para dúvidas gerais;
- agenda só usa serviço como entidade selecionável quando a skill de agenda
  estiver habilitada.

### Documentos

Hoje: principal camada vetorial.

Evolução:

- virar complemento, não caminho principal;
- ter limites claros de tipo, tamanho e retenção;
- passar por preview e indexação automática;
- fontes devem indicar origem e trecho.

## MVP proposto para essa evolução

### Fase K1 — Documento e modelo mental

- registrar esta arquitetura;
- atualizar `KNOWLEDGE.md` e `CONVERSATION_FLOW.md` para refletir a direção;
- manter comportamento atual até a implementação.

### Fase K2 — Schema de onboarding

- criar entidade de respostas de onboarding por Company/Knowledge Base;
- versionar perguntas internas;
- permitir salvar rascunho e publicar.
  **Desenhado neste documento; implementação pendente.**

### Fase K3 — Geração de conhecimento estruturado

- gerar FAQ, regras, perfil, serviços e produtos a partir do onboarding;
- permitir edição manual depois da geração;
- registrar origem como `onboarding`.
  **Implementado no backend como base inicial.**

### K3 implementado — contrato backend inicial

O backend possui uma primeira versão do fluxo:

```text
POST onboarding-runs
→ salva respostas e gera preview
→ usuário revisa na futura UI
→ POST preview recalcula o rascunho
→ POST publish cria/atualiza Knowledge estruturado
```

Endpoints:

| Método e endpoint | Uso |
| --- | --- |
| `POST /knowledge/bases/{base_id}/onboarding-runs` | cria rascunho com `answers` |
| `GET /knowledge/bases/{base_id}/onboarding-runs` | lista execuções da base |
| `GET /knowledge/bases/{base_id}/onboarding-runs/{run_id}` | consulta execução |
| `PATCH /knowledge/bases/{base_id}/onboarding-runs/{run_id}` | troca respostas do rascunho |
| `POST /knowledge/bases/{base_id}/onboarding-runs/{run_id}/preview` | recalcula preview |
| `POST /knowledge/bases/{base_id}/onboarding-runs/{run_id}/publish` | publica em Regras, FAQ, Produtos e Serviços |

Campos iniciais aceitos em `answers`:

- `business.public_name`;
- `business.segment`;
- `business.short_description`;
- `business.main_offers`;
- `business.differentiators`;
- `business.not_served`;
- `business.address`;
- `business.reference_point`;
- `business.service_hours`;
- `business.holidays`;
- `business.payment_methods`;
- `business.parking_or_access`;
- `agent.tone`;
- `agent.emoji_usage`;
- `agent.disclosure`;
- `agent.handoff_rules`;
- `agent.forbidden_topics`;
- `agent.never_promise`;
- `services`;
- `products`;
- `faqs`.

`services` e `products` aceitam listas de objetos. Exemplo:

```json
{
  "services": [
    {
      "name": "Consulta inicial",
      "description": "Avaliação de necessidade do cliente.",
      "category": "Atendimento",
      "preco": "120.00",
      "duracao_minutos": 60,
      "exige_agendamento": true
    }
  ]
}
```

Proteções atuais:

- a publicação exige Owner;
- Base arquivada não pode receber publicação;
- execução já publicada não pode ser publicada novamente;
- Produtos e Serviços com mesmo nome na mesma Base são atualizados, evitando
  duplicidade simples;
- FAQ e Regras publicadas por onboarding são rastreadas por `source_code`, para
  permitir atualização em novas publicações.

Ainda não faz parte do K3:

- tela visual do onboarding;
- criação automática de Knowledge Base;
- indexação semântica das fontes estruturadas;
- bloqueio fino para preservar edição manual campo a campo;
- fonte semântica dedicada além das tabelas estruturadas.

### K4 iniciado — catálogo editável de perguntas

As perguntas do onboarding agora têm uma fonte da verdade editável em arquivo:

```text
backend/app/knowledge/onboarding_templates/default_business_v1.json
```

Esse arquivo organiza:

- seções/categorias;
- perguntas;
- textos de ajuda;
- tipo de campo;
- obrigatoriedade;
- limites de tamanho/lista;
- opções de select;
- destinos de publicação.

Regra importante: o campo `code` de cada pergunta deve ser estável. Ele é usado
para salvar respostas, gerar preview e rastrear publicações. Você pode alterar
`label`, `help_text`, `placeholder`, ordem e categoria com mais liberdade, mas
renomear `code` equivale a criar uma pergunta nova.

Endpoints para a futura UI:

| Método e endpoint | Uso |
| --- | --- |
| `GET /knowledge/onboarding-templates` | lista templates disponíveis |
| `GET /knowledge/onboarding-templates/default_business_v1` | retorna seções e perguntas do template padrão |

Ao adicionar ou editar perguntas, rode:

```bash
cd backend
./.venv/bin/pytest -q tests/test_knowledge_onboarding.py
```

Esse teste valida o JSON, códigos duplicados e a estrutura mínima do template.

### K4.1 implementado — primeira UI interna do onboarding

A Base de Conhecimento possui uma aba `Onboarding` no frontend. Ela:

- carrega o template por `GET /knowledge/onboarding-templates/default_business_v1`;
- renderiza as perguntas por seções;
- salva rascunho em `onboarding-runs`;
- gera preview sem publicar;
- publica Regras, FAQ, Produtos e Serviços na Base;
- recarrega a Base após publicação para refletir o conteúdo gerado.

### K4.2 implementado — campos repetíveis no onboarding

Os campos complexos `services`, `products` e `faqs` deixaram de ser editados
como JSON cru na interface. A aba `Onboarding` agora apresenta:

- FAQ com cartões repetíveis de pergunta e resposta;
- Serviços com nome, categoria, descrição, preço, duração e opção de exigir
  agendamento;
- Produtos com nome, categoria, descrição, preço, SKU/código e unidade.

Internamente, a UI continua convertendo esses campos para o mesmo payload aceito
pelos endpoints de `onboarding-runs`. Isso preserva o contrato do backend e
deixa o teste manual muito mais amigável.

### K4.3 implementado — nova revisão após publicação

Quando uma execução de onboarding está `published`, a UI agora mostra o conteúdo
publicado em modo somente leitura e oferece o botão `Criar nova revisão`.

Essa nova revisão:

- cria uma nova `onboarding-run` usando o mesmo template vigente;
- reaproveita as respostas da execução publicada como ponto de partida;
- volta ao estado editável, permitindo salvar rascunho, gerar preview e publicar
  novamente;
- preserva a execução publicada anterior como histórico/auditoria.

O preview também passou a mostrar mais detalhes de catálogo, como categoria,
preço, duração, disponibilidade e exigência de agendamento, facilitando a
revisão antes de publicar.

### K4.4 implementado — validação visual de obrigatórios

A aba `Onboarding` agora valida os campos obrigatórios antes de salvar rascunho,
gerar preview ou publicar. Quando faltar informação essencial:

- a ação é bloqueada antes de chamar a API;
- um alerta lista os campos obrigatórios pendentes;
- cada campo pendente recebe destaque visual;
- ao preencher, o destaque desaparece automaticamente.

Esse corte evita publicar uma Base com lacunas fundamentais, como nome público,
segmento, descrição, ofertas principais, horário de atendimento ou tom do
Funcionário Virtual.

Pendências visuais pós-K4.4:

- mostrar diff entre preview e conteúdo já existente;
- melhorar preview para edição item a item antes de publicar (K4 item 10,
  candidata futura no QUADRO).

### K4.5 implementado — onboarding dividido (spec 0004)

O onboarding saiu da aba de uma Base e virou dois fluxos com o mesmo motor de
template, run, preview e publicação:

- **Onboarding da Empresa** (`/app/conhecimento/onboarding`, "Contar sobre a
  empresa"): seções `scope=company`, uma por passo, com indicador de
  progresso, rascunho salvo por `PATCH` a cada troca de passo e Revisão com o
  preview (Perfil campo a campo com "vazio" destacado, Políticas, FAQ,
  Catálogo, lacunas e faixa de completude). Publicar grava o Perfil e publica
  na Base principal, criada se faltar.
- **Onboarding do Funcionário**: o formulário do Agent tem três etapas
  (Identidade, Comportamento, Conhecimento e agenda). A etapa 2 usa as
  perguntas `scope=agent` do mesmo template e grava direto nos campos do
  Agent. Há sugestões determinísticas a partir do Perfil
  (`GET /agents/suggestions`) e, se o último run publicado tiver
  comportamento pendente, a etapa 2 abre pré-preenchida e o salvamento envia
  `apply_onboarding_run_id`.
- Runs são da Company (`/knowledge/onboarding-runs*`), com um rascunho por
  Company e revisão pelo backend (`/revisions`). O painel antigo dentro da
  Base foi removido.
- Todo Agent nasce associado à Base principal quando o formulário não escolhe
  Bases.

### Fase K5 — Indexação semântica de fontes estruturadas

- criar índice/chunks também para FAQ, Regras, Produtos e Serviços;
- manter metadados de tipo, origem, prioridade e status;
- permitir reindexar ao editar.

### Fase K6 — AI Engine mais natural

- ajustar retrieval para buscar fontes estruturadas semânticas antes ou junto de
  documentos;
- reduzir respostas diretas de FAQ para casos econômicos/fallback;
- usar o modelo para reescrever respostas com base nas fontes.

### Fase K4 — Interface de onboarding

- criar tela guiada na área de Conhecimento; **concluído (K4.5, spec 0004)**
- mostrar completude da base; **concluído na Revisão do onboarding**
- sugerir lacunas antes de ativar o Agent em canal real (checklist de
  prontidão na Home: spec 0007).

## Fora do escopo deste documento

- fluxo de agendamento;
- cancelamento/remarcação;
- cobrança por créditos;
- integração externa com GiroBox;
- múltiplos calendários;
- CRM/ERP.

Esses temas podem consumir o conhecimento gerado aqui, mas possuem contratos e
risco operacional próprios.

## Critério de sucesso

Uma empresa nova deve conseguir criar um Funcionário Virtual útil respondendo um
onboarding guiado, sem precisar entender embeddings, RAG, chunks ou prompt.

O Agent deve:

- responder perguntas comuns com naturalidade;
- citar apenas informações existentes nas fontes;
- pedir atendimento humano quando faltar evidência;
- não prometer ações reais sem módulo transacional;
- permitir manutenção simples pela empresa.
