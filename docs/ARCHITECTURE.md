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

## AI Engine

Fluxo normal:

1. resolver Company, Channel, Conversation e Agent;
2. verificar estado da conversa e horário do Agent;
3. recuperar memória recente válida;
4. buscar somente conhecimento permitido;
5. construir contexto interno;
6. executar o modelo configurado;
7. validar resposta, evidência e necessidade de humano;
8. persistir Message e job do outbox;
9. entregar pelo adapter configurado.

O prompt final é construção interna. Regras do Agent não substituem regras da
plataforma. Quando a evidência é insuficiente, o pipeline informa o cliente e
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

