# GuildBox — Arquitetura

## Visão geral

O sistema é um monólito modular com frontend separado e workers assíncronos:

```text
React/Vite
    │ HTTP/JWT
FastAPI ── PostgreSQL + pgvector
    │
    ├── Redis/Dramatiq ── workers
    ├── Provedores de IA ── Ollama local/remoto ou OpenAI-compatible
    │   └── chat, planner, agenda V2 e embeddings (factories independentes)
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

pgvector armazena embeddings de chunks. A identidade do espaço vetorial e a
dimensão precisam coincidir entre indexação e consulta; a reindexação de
documentos substitui chunks e metadados em uma transação. Veja
[OFFLINE.md](OFFLINE.md) para compatibilidade legada e troca de modelos.
Redis não é fonte de verdade: auxilia
fila, lease e execução assíncrona. Mensagens e jobs de entrega são criados
atomicamente no banco.

Migrations Alembic evoluem schema, índices e constraints; não são seeds.

## Agent Runtime e AI Engine

Fluxo normal:

1. resolver Company, Channel, Conversation e Agent;
2. verificar estado da conversa e horário do Agent;
3. recuperar memória recente válida;
4. chamar `agent_runtime.run_agent_turn`;
5. guardrails pré (mensagem vazia, pedido explícito de humano);
6. roteador por inferência decide a rota do turno (planner no modo `llm`,
   padrão; modelo principal com ferramentas no modo `tools`);
7. executar a rota: resposta fixa, handoff, agenda V2 ou AI Engine;
8. no AI Engine, buscar somente conhecimento permitido e o catálogo da tabela;
9. construir as mensagens do modelo e executá-lo;
10. validar resposta, evidência e necessidade de humano;
11. persistir Message e job do outbox;
12. entregar pelo adapter configurado.

`conversations` continua dono de estado operacional, persistência da resposta e
outbox. `agent_runtime` decide o resultado lógico do turno. `ai` continua
responsável por RAG, prompt, provider, validação e telemetria de uso do modelo.
Essa separação prepara futuras skills/tools sem acoplar o domínio a LangChain,
LangGraph ou outro framework cedo demais.

Capabilities do runtime seguem contrato simples: recebem Company, Customer,
Conversation, Agent, mensagem inbound e histórico recente; podem retornar uma
resposta ou `None`; nunca enviam mensagem por canal. Hoje a capability de agenda
usa o motor interno do GuildBox. Futuramente, um adapter GiroBox pode substituir
ou complementar consulta de disponibilidade e criação de reserva sem alterar o
pipeline de Conversations.

Roteamento por inferência (specs 0008 e 0009): com `AGENT_ROUTER=llm`
(padrão), um planner com saída JSON validada decide a rota do turno (resposta,
catálogo, agenda, humano, esclarecimento, social ou resposta a oferta de
humano) vendo histórico e estado; guardrails determinísticos rodam antes
(pedido explícito de humano) e depois (validador). Falha do planner tem um
fallback final explícito e seguro (resposta fixa que pede para reformular e
indica como chamar um atendente), sem modelo principal nem agenda. Com
`AGENT_ROUTER=tools` (opt-in), o modelo principal planeja e responde na mesma
chamada usando ferramentas com limites e precedência terminal, e cai no `llm`
quando o modelo não suporta ferramentas. O roteador determinístico por
intenção, os classificadores e a agenda V1 foram removidos na 0009.

Detalhes operacionais de roteamento, ordem de parada e busca de conhecimento ficam
em `docs/features/CONVERSATION_FLOW.md`.

O prompt final é construção interna (spec 0005): um `system` com as regras da
plataforma, o bloco do Funcionário (identidade, objetivo, tom, emojis,
"chame um atendente quando", "não responda sobre", "nunca prometa", regras
livres), o complemento do Agent e a Ficha da Empresa; o histórico como turnos
reais `user`/`assistant`; e um último `user` com os dados recuperados
(marcados como não instruções) e a mensagem do cliente. O provider recebe
essas mensagens por `AIProvider.chat(messages, response_format=..., tools=...)`. Regras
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
- a conversa de agenda é conduzida pelo especialista V2 a partir da decisão do
  roteador (`AppointmentDraft` da V1 ficou só como tabela);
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
- Ollama local/remoto ou OpenAI-compatible por função, sem dependência
  obrigatória do Ollama Cloud;
- modalidade nativa offline: PostgreSQL, Redis, Ollama, API, worker e Vite em
  namespace de rede isolado, com storage local e entrega simulada/desabilitada
  (0010 em revisão; ver [OFFLINE.md](OFFLINE.md));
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
