# GuildBox — Estado atual

**Atualização:** 2026-07-27  
**Backend:** 197 testes; Ruff aprovado; Alembic `b52e8f1a7c30`.  
**Frontend:** 38 testes; ESLint e build de produção aprovados.

Este documento responde apenas “o que existe agora?”. Regras ficam em
[PRODUCT.md](PRODUCT.md); sequência futura em [ROADMAP.md](ROADMAP.md).

## Marco atual

O núcleo técnico, o fluxo Instagram inbound/outbound e o frontend de operação
manual estão funcionais. A agenda administrativa S2/S3 também está pronta. O
produto ainda não é um SaaS de produção autônomo.

## Pronto

### Plataforma

- Company, Owner, Operator e isolamento multi-tenant;
- signup, login, convite e recuperação de senha;
- configuração da empresa e equipe;
- CORS configurável e inventário de ambiente;
- ambiente Docker local e Compose de produção preparado.

### Canais e atendimento

- Channel Instagram lógico;
- um Profile Zernio por Company, criado ou recuperado sob demanda;
- conexão, callback, saúde, reconexão e desconexão;
- webhook HMAC, anti-replay e deduplicação;
- inbound real do Instagram;
- outbound manual ou automático conforme ambiente;
- Customer, Conversation, Message e estados de atendimento;
- handoff, assumir, liberar, devolver à IA, fechar e reabrir;
- resposta humana idempotente;
- outbox com retry, lease, autorização, dead-letter e recibos;
- eventos `sent`, `delivered`, `read` e `failed`.

### Funcionários Virtuais e IA

- CRUD, ativação, pausa, agenda e comportamento fora do horário;
- somente um Agent ativo por Channel;
- propostas de alteração de Operator;
- Playground efêmero;
- Ollama Cloud para chat;
- fallback seguro e handoff por conhecimento insuficiente;
- telemetria técnica das chamadas de modelo.

### Conhecimento

- Bases associadas explicitamente a Agents;
- regras, FAQ, produtos e serviços;
- CSV/XLSX com processamento e preview;
- chunks, embeddings, pgvector e retrieval;
- storage local substituível por S3/R2.

### Frontend

- autenticação e shell responsivo;
- Home operacional;
- empresa, equipe e canais;
- Funcionários Virtuais, aprovações e Playground;
- conhecimento e documentos;
- Inbox e resposta humana;
- operação do outbox;
- conexão e saúde Zernio;
- agenda administrativa.

### Agendamentos S0–S3

- profissionais, serviços executados e regras semanais;
- bloqueios pontuais;
- motor de slots;
- reserva manual idempotente com snapshots;
- prevenção PostgreSQL de sobreposição;
- cancelamento com motivo e autoria;
- Owner configura; Owner e Operator operam reservas;
- dados demo para `ciro@ciro.com`;
- tela `/app/agendamentos`.

## Lacunas atuais

### Próximo corte: agenda S4

- detectar intenção de agendamento;
- persistir e evoluir `AppointmentDraft`;
- coletar serviço, período e preferência;
- oferecer slots reais;
- exigir confirmação explícita;
- criar reserva pelo comando transacional;
- validar no Playground e depois no Instagram.

### MVP operacional

- configuração da automação outbound pela interface;
- paginação de Conversations e Messages;
- drainer periódico e alertas básicos;
- teste E2E completo sem intervenção técnica.

### Produção

- Resend com domínio verificado;
- S3/R2;
- Neon e Upstash implantados;
- backups, métricas e alertas;
- retenção e revisão de segurança;
- acessibilidade e testes E2E.

## Adiado

- WhatsApp e Messenger;
- Stripe, planos, créditos e cobrança;
- relatórios avançados;
- anexos em conversas;
- múltiplas unidades;
- integração GiroBox e calendários;
- marketplace e API pública.

## Decisões ainda abertas para agenda

- antecedência mínima;
- horizonte máximo;
- política de feriados;
- alteração manual para `completed` e `no_show`;
- regra de seleção entre profissionais equivalentes;
- disponibilidade de agenda fora do horário de atendimento do Agent.

## Próxima atualização

Ao concluir S4, registrar aqui apenas o novo estado e a próxima lacuna. Detalhes
do contrato ficam em [features/SCHEDULING.md](features/SCHEDULING.md).

