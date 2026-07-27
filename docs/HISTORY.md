# GuildBox — Histórico resumido

Este arquivo registra marcos, não instruções. Estado vigente:
[STATE.md](STATE.md).

## 2026-07-08 — Fundação

- FastAPI modular, PostgreSQL e Alembic;
- Company, User, JWT, Owner e Operator;
- Channels e isolamento multi-tenant.

## 2026-07-21 — Funcionários Virtuais e conhecimento

- Agents, agenda, ativação e governança;
- convites e recuperação de senha;
- Bases associadas a Agents;
- regras, FAQ, produtos e serviços;
- preparação de Resend e inventário de ambiente.

## 2026-07-22 — IA e atendimento

- Playground e retrieval;
- Customer, Conversation e Message;
- handoff e pipeline;
- observabilidade de IA;
- outbox, workers e gateway de canais;
- descoberta e adapters iniciais da Zernio.

## 2026-07-23 — Instagram e frontend

- webhook inbound e outbound real no Instagram;
- banco de teste isolado;
- ambiente Docker local;
- React/Vite com autenticação, empresa, equipe e canais;
- Agents, Playground, conhecimento, documentos e Inbox;
- operação protegida do outbox.

## 2026-07-24 — Operação autônoma

- cards de canais da Home;
- retorno explícito do atendimento para a IA;
- modo `zernio_auto`;
- detecção de conhecimento insuficiente com handoff;
- eventos e estados de entrega.

## 2026-07-27 — Conexão e agenda

- recuperação automática de Profile Zernio obsoleto;
- domínio de agendamentos S0/S1;
- API administrativa S2;
- frontend de agenda S3;
- 197 testes no backend e 38 no frontend;
- migration atual `b52e8f1a7c30`.

## 2026-07-27 — Consolidação documental

- criado `README.md` como único ponto de entrada;
- documentação agrupada em produto, arquitetura, estado, roadmap, execução,
  funcionalidades e integrações;
- visão, proposta e regras redundantes consolidadas em `PRODUCT.md`;
- roadmaps de backend/frontend consolidados em `ROADMAP.md`;
- notas de sessão e histórico detalhado substituídos por marcos;
- snapshot bruto da Zernio removido do contexto ativo;
- referências antigas no código e na documentação corrigidas.

## Próximo marco

S4: agendamento conversacional com `AppointmentDraft`, slots reais e
confirmação explícita.

## Regra para novos registros

Adicionar somente um bloco curto por marco concluído: resultado, proteção
relevante, validação e próximo passo. Detalhes operacionais pertencem ao
documento da funcionalidade e ao histórico do Git.
