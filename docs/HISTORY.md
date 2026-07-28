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

## 2026-07-27 — Organização dos testes do frontend

- specs do frontend movidas para `frontend/src/test/specs`;
- estrutura de testes passou a espelhar as áreas do app: app, api, auth e
  features;
- `frontend/src/test/README.md` documenta onde criar novos testes.

## 2026-07-27 — Atalhos de ambiente

- adicionados `make local-restart` e `make prod-restart`;
- ambos reiniciam sem apagar volumes;
- documentação de desenvolvimento atualizada com os novos comandos.

## 2026-07-27 — Agenda conversacional S4 inicial

- pipeline de Conversation passa a interceptar pedidos simples de agenda antes
  do LLM geral;
- `AppointmentDraft` mantém estado por conversa até a confirmação explícita;
- serviços são resolvidos somente das Bases associadas ao Agent;
- slots reais são oferecidos e a reserva confirmada nasce com origem `agent`;
- testes cobrem pedido, escolha de opção e confirmação sem chamar o LLM.

## 2026-07-27 — Respostas instantâneas

- cumprimentos de chegada como “Oi”, “E aí”, “Bom dia” e “Tudo bem?”
  respondem sem provider de IA;
- agradecimentos simples como “Obrigado!” e “Valeu” respondem sem provider de
  IA;
- despedidas como “Tchau”, “Até mais” e “Falou” respondem sem provider de IA;
- Playground e Conversation compartilham o mesmo atalho;
- não há registro de `AIUsageRecord` para essas respostas;
- mensagens operacionais maiores, como “Oi, quero agendar”, seguem para o fluxo
  normal.

## 2026-07-27 — Troca controlada de Channel

- Owner pode alterar o Channel de um Agent já criado;
- Agent pausado pode ser movido livremente para Channel da mesma Company;
- Agent ativo não pode ser movido para Channel que já tenha outro Agent ativo;
- frontend exibe seletor de canal na edição do Agent para Owner.

## 2026-07-27 — Refinos de seleção de agenda

- escolha de slot aceita nome do profissional quando a opção oferecida é única;
- preferência por profissional passa a ser preservada no `AppointmentDraft`;
- períodos simples como manhã, tarde e noite filtram as opções;
- horário explícito posterior substitui o período anterior;
- mensagens como “8 horas com a Ana” selecionam profissional e horário juntos.

## 2026-07-27 — Agenda S4.1: conversa natural

- ofertas de agenda passaram a ser agrupadas por período para não esconder
  horários da tarde/noite;
- preferência por profissional reoferece opções filtradas quando houver mais de
  um horário possível;
- desistência explícita cancela o `AppointmentDraft` e libera a Conversation
  para voltar ao atendimento geral;
- cumprimentos simples durante um `AppointmentDraft` ativo lembram o contexto em
  andamento, sem reoferecer os slots automaticamente;
- mensagens fora do tema durante um rascunho ativo pausam a marcação e pedem
  confirmação explícita para cancelar antes de voltar ao atendimento geral;
- documentação da política conversacional de agenda atualizada.

## 2026-07-27 — Dados demo de conhecimento

- criado seed idempotente de conhecimento para a Barbearia Vintage;
- seed popula regras, FAQ, serviços e produtos em Base existente ou demo;
- adicionados CSVs locais para upload manual e teste de processamento,
  indexação, embeddings e busca semântica.

## 2026-07-27 — Ajustes de conversa real

- cumprimentos compostos como “Olá tudo bem? Boa noite” passam a usar resposta
  instantânea sem consumir LLM;
- tela de detalhe da conversa rola automaticamente para a última mensagem ao
  abrir ou atualizar o histórico.

## 2026-07-27 — Robustez do conhecimento

- busca estruturada ignora mais termos genéricos em perguntas naturais;
- FAQ com correspondência forte recupera a resposta cadastrada quando o modelo
  tenta encaminhar indevidamente por conhecimento insuficiente;
- fallback de conhecimento insuficiente ficou mais curto;
- formulário de Agent ganhou tom por presets e campos livres mais orientados.

## 2026-07-27 — Agenda como recurso configurável

- adicionado `appointments_enabled` ao Agent, desligado por padrão;
- pipeline conversacional só entra no fluxo de agenda quando esse recurso está
  habilitado no Funcionário Virtual;
- formulário de Agent ganhou controle explícito para ligar agendamentos por
  conversa;
- testes cobrem criação/edição do campo e ignoram intenção de agenda quando o
  recurso está desligado.

## Próximo marco

S4.2: validar a agenda pelo Instagram/Zernio e adicionar preview no Playground.

## Regra para novos registros

Adicionar somente um bloco curto por marco concluído: resultado, proteção
relevante, validação e próximo passo. Detalhes operacionais pertencem ao
documento da funcionalidade e ao histórico do Git.
