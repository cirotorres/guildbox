# GuildBox — Arquitetura

## Visão geral

O sistema é um monólito modular com frontend separado e workers assíncronos:

```text
React/Vite
    │ HTTP/JWT
FastAPI ── PostgreSQL + pgvector
    │
    ├── Redis/Dramatiq ── workers
    ├── Ollama Cloud ── chat
    ├── Ollama local ── embeddings no desenvolvimento
    ├── Zernio ── Instagram e futuros canais
    └── storage local ── futuro S3/R2
```

Não há núcleo Rails no código atual. Company, autenticação, domínio, IA e canais
estão no backend Python; React é apenas a interface.

## Backend

`backend/app/` é organizado por domínio:

| Módulo | Responsabilidade |
|---|---|
| `auth`, `companies` | identidade, tenant, equipe e permissões |
| `channels` | canais lógicos, Zernio, webhooks e entrega |
| `agents` | configuração e governança dos Funcionários Virtuais |
| `agent_runtime` | orquestra capabilities habilitadas do Agent por turno |
| `knowledge`, `documents` | conhecimento estruturado e arquivos |
| `ai` | provider, retrieval, contexto, validação e uso |
| `conversations` | clientes, histórico, handoff, pipeline e outbox |
| `scheduling` | profissionais, disponibilidade, slots e reservas |
| `workers` | tarefas assíncronas |

`backend/app/api/router.py` apenas agrega routers em `/api/v1`.

## Frontend

`frontend/` usa React, Vite e TypeScript. Regras:

- cliente HTTP central em `src/api`;
- componentes não executam `fetch` diretamente;
- backend sempre revalida permissões;
- estados inexistentes não são simulados como dados reais;
- UUIDs e payloads técnicos não aparecem para o usuário;
- Owner e Operator recebem interfaces compatíveis com suas permissões.

## Persistência

PostgreSQL é a fonte de verdade. UUIDs identificam entidades. Tabelas de negócio
possuem `company_id` quando o isolamento não puder ser derivado diretamente.

pgvector armazena embeddings de chunks. Redis não é fonte de verdade: auxilia
fila, lease e execução assíncrona. Mensagens e jobs de entrega são criados
atomicamente no banco.

Migrations Alembic evoluem schema, índices e constraints; não são seeds.

## Agent Runtime e AI Engine

Fluxo normal:

1. resolver Company, Channel, Conversation e Agent;
2. verificar estado da conversa e horário do Agent;
3. recuperar memória recente válida;
4. chamar `agent_runtime.run_agent_turn`;
5. testar capabilities habilitadas do Agent, como agenda conversacional;
6. quando nenhuma capability determinística responder, chamar o AI Engine;
7. buscar somente conhecimento permitido;
8. construir contexto interno;
9. executar o modelo configurado;
10. validar resposta, evidência e necessidade de humano;
11. persistir Message e job do outbox;
12. entregar pelo adapter configurado.

`conversations` continua dono de estado operacional, persistência da resposta e
outbox. `agent_runtime` decide o resultado lógico do turno. `ai` continua
responsável por RAG, prompt, provider, validação e telemetria de uso do modelo.
Essa separação prepara futuras skills/tools sem acoplar o domínio a LangChain,
LangGraph ou outro framework cedo demais.

Antes das capabilities, o runtime classifica a mensagem em `AgentIntent`. O
roteador determinístico cobre saudações, agradecimentos, despedidas, pedido de
humano, pergunta informativa sobre agenda, pedido operacional de agendamento,
ambiguidade de agenda e assunto geral.

O roteamento de intenção possui camadas progressivas:

1. **Determinístico bloqueante:** casos óbvios, como cumprimento,
   agradecimento, despedida e pedido humano, são decididos sem embeddings ou
   LLM.
2. **Intent embeddings opcional:** quando `INTENT_EMBEDDINGS_ENABLED=true`, a
   mensagem é comparada com exemplos versionados por intenção em
   `agent_runtime/intent_embeddings.py`. A decisão só é aceita quando passa por
   `INTENT_EMBEDDINGS_MIN_SIMILARITY` e também abre margem mínima contra a
   segunda melhor intenção em `INTENT_EMBEDDINGS_MARGIN`.
3. **LLM pequeno opcional:** quando `INTENT_CLASSIFIER_ENABLED=true`, um modelo
   pequeno classifica a intenção apenas se as camadas anteriores não resolverem.
   Ele deve retornar somente `{intent, confidence}` dentro do contrato
   `AgentIntent`.
4. **Fallback determinístico:** falha de embedding, falha de LLM, JSON inválido,
   baixa confiança ou empate semântico voltam para o roteador determinístico.

Essa arquitetura permite manter `OLLAMA_CHAT_MODEL` com um modelo maior, como
`gpt-oss:120b`, usar `INTENT_CLASSIFIER_MODEL` com um modelo menor, como
`qwen3.5:4b`, e usar o provider de embeddings já configurado para documentos
como roteador semântico barato antes de consumir chat.

Capabilities do runtime seguem contrato simples: recebem Company, Customer,
Conversation, Agent, mensagem inbound e histórico recente; podem retornar uma
resposta ou `None`; nunca enviam mensagem por canal. Hoje a capability de agenda
usa o motor interno do GuildBox. Futuramente, um adapter GiroBox pode substituir
ou complementar consulta de disponibilidade e criação de reserva sem alterar o
pipeline de Conversations.

Roteamento por inferência (spec 0008): com `AGENT_ROUTER=llm`, um planner com
saída JSON validada decide a rota do turno (resposta, catálogo, agenda,
humano, esclarecimento, social ou resposta a oferta de humano) vendo histórico
e estado; guardrails determinísticos rodam antes (pedido explícito de humano)
e depois (validador), e qualquer falha do planner cai no roteador
determinístico, que continua sendo o padrão até a meta de avaliação.

Detalhes operacionais de intenção, ordem de parada e busca de conhecimento ficam
em `docs/features/CONVERSATION_FLOW.md`.

O prompt final é construção interna (spec 0005): um `system` com as regras da
plataforma, o bloco do Funcionário (identidade, objetivo, tom, emojis,
"chame um atendente quando", "não responda sobre", "nunca prometa", regras
livres), o complemento do Agent e a Ficha da Empresa; o histórico como turnos
reais `user`/`assistant`; e um último `user` com os dados recuperados
(marcados como não instruções) e a mensagem do cliente. O provider recebe
essas mensagens por `AIProvider.chat(messages, response_format=...)`. Regras
do Agent não substituem regras da plataforma. Quando a evidência é insuficiente, o pipeline informa o cliente e
move a Conversation para `waiting_human`.

## Documentos e RAG

```text
upload → processamento → preview → indexação → chunks + embeddings → retrieval
```

Processamento interpreta CSV/XLSX e prepara conteúdo. Indexação transforma o
conteúdo em chunks vetoriais. Catálogo estruturado continua consultável sem
depender exclusivamente de embeddings.

## Canais e outbox

Inbound entra por webhook assinado, é normalizado, deduplicado e persistido.
Outbound é persistido antes da rede e usa:

- idempotência;
- autorização manual quando configurada;
- lease e retry;
- dead-letter;
- recibos e reconciliação de eventos fora de ordem.

Adapters isolam a API externa. Zernio não define o modelo multi-tenant interno.

## Agenda

O motor de agenda é determinístico:

- serviços vêm de `Knowledge`/`ServiceDetails`;
- profissionais, regras e bloqueios são relacionais;
- slots consideram fuso, duração, bloqueios e reservas;
- exclusion constraint impede sobreposição;
- `AppointmentDraft` prepara a futura coleta conversacional;
- o comando final revalida tudo sem confiar no LLM.

## Memória do cliente

Ainda não há memória resumida persistente do Customer além de Conversations,
Messages, `memory_reset_at` e registros operacionais como Appointments. A
evolução recomendada é uma memória curta, auditável e isolada por Company:

- identidade externa do cliente e canais usados;
- preferências explícitas e estáveis;
- resumo das últimas conversas relevantes;
- últimos agendamentos e status;
- pendências abertas e handoffs recentes;
- timestamps, origem e opção de reset.

Essa memória deve ser gerada por tarefa controlada ou capability própria,
entrar no prompt como dado não confiável para continuidade e nunca substituir
Knowledge, permissões ou dados relacionais.

## Infraestrutura

Desenvolvimento:

- PostgreSQL + pgvector local persistente;
- Redis local;
- Ollama local para embeddings;
- Ollama Cloud para chat;
- Zernio real somente quando o modo de entrega permitir.

Produção está preparada para serviços externos como Neon, Upstash, Ollama
Cloud, S3/R2 e Resend, mas a implantação ainda não foi validada.

## Princípios

- começar com monólito modular;
- transação antes de efeitos externos;
- tenant derivado, nunca aceito cegamente;
- idempotência em fronteiras;
- observabilidade sem vazamento de segredo;
- dados reais em vez de métricas fictícias;
- separar domínio de fornecedor;
- adicionar complexidade somente quando houver necessidade validada.
