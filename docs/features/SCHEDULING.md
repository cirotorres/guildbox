# GuildBox — Agendamentos

Este documento concentra o contrato funcional da agenda. Estado geral e
sequência ficam em [../STATE.md](../STATE.md) e [../ROADMAP.md](../ROADMAP.md).

## Decisão central

O LLM conduz a conversa, mas não grava um agendamento diretamente. Ele produz
uma intenção e campos candidatos. O backend resolve IDs pertencentes à Company,
consulta disponibilidade, exige confirmação explícita e executa um comando
idempotente.

Serviço, preço e duração vêm do catálogo estruturado de Knowledge. Profissionais,
disponibilidade, bloqueios e reservas são dados operacionais relacionais; não
dependem de embeddings.

O horário semanal do Agent define quando a IA atende. A disponibilidade do
Professional define quando o serviço pode acontecer. São agendas independentes.

## Contrato inicial

- uma conversa agenda um serviço por vez no MVP;
- `AppointmentItem` já permite múltiplos itens para evolução posterior;
- o cliente pode escolher um profissional ou aceitar qualquer disponível;
- a duração vem de `ServiceDetails`, com override opcional por profissional;
- o passo inicial dos slots é de 15 minutos;
- somente confirmação explícita cria a reserva;
- preço, serviço e profissional são preservados como snapshots;
- o payload canônico GuildBox será convertido por adapters quando GiroBox,
  Google Calendar ou outro provedor for integrado.

## Pipeline prevista

1. detectar a intenção `appointment.create`;
2. abrir ou recuperar um `AppointmentDraft` da Conversation;
3. resolver o serviço somente nas bases associadas ao Agent;
4. coletar serviço, data ou período e preferência de profissional;
5. consultar slots no motor determinístico;
6. oferecer opções ao cliente;
7. registrar a opção selecionada e consultar novamente;
8. apresentar resumo de confirmação;
9. vincular a mensagem explícita de confirmação;
10. criar `Appointment` e `AppointmentItem` em transação;
11. enviar a confirmação pelo fluxo normal do outbox.

Se o horário for ocupado durante a conversa, a criação falha sem duplicação e o
Agent oferece novas opções. Informação ambígua deve gerar pergunta; ausência de
serviço ou impossibilidade operacional pode gerar handoff.

## Payload canônico

O comando interno recebe IDs e dados conversacionais, mas nunca aceita preço,
duração, `company_id` ou nome de serviço calculados pelo LLM. Esses valores são
resolvidos e validados no servidor.

Campos principais:

- `service_id`;
- `professional_id`;
- `starts_at` com timezone;
- `customer_id` e `conversation_id`, quando originado no atendimento;
- `created_by_agent_id` ou `created_by_user_id`;
- `confirmation_message_id` para criação conversacional;
- `idempotency_key`;
- nome/contato do cliente e observação.

## Entregas concluídas — S0 a S3

- profissionais e vínculos com serviços;
- regras semanais e bloqueios pontuais;
- motor de slots;
- reserva confirmada idempotente;
- proteção PostgreSQL contra sobreposição por profissional;
- snapshots e rascunho conversacional persistente;
- migration `a47d9c2e6b10`;
- carga idempotente direcionada por e-mail;
- API administrativa multi-tenant para serviços, profissionais, horários,
  bloqueios, slots e reservas;
- criação manual idempotente e cancelamento auditado;
- Owner configura a agenda; Owner e Operator operam reservas;
- tela `/app/agendamentos` com filtros, detalhes, criação, cancelamento e
  configuração;
- migration de auditoria `b52e8f1a7c30`.

## Dados locais de demonstração

O script `backend/scripts/seed_scheduling_demo.py` procura explicitamente
`ciro@ciro.com`; se o usuário não existir, não altera nada.

Com o ambiente local ativo, a carga pode ser repetida por:

```bash
make local-seed-scheduling-demo
```

Na Company encontrada foram preparados:

- Base `Agenda Demo GuildBox`;
- serviços Corte de cabelo, Barba completa e Consultoria de imagem;
- profissionais Ana e Rafael;
- janelas de segunda a sexta, 08h–12h e 13h–18h;
- associação automática da Base aos Agents já existentes nessa Company.

Na primeira execução não havia Agent nessa Company, portanto nenhuma associação
foi criada. O script é idempotente e poderá ser executado novamente após a
criação do Agent.

## Próximo corte

### S4 — Pipeline do Agent

- intenção e extração estruturada;
- máquina de estados de `AppointmentDraft`;
- confirmação explícita;
- integração ao pipeline de Conversation e outbox;
- testes no Playground sem persistir reservas reais;
- teste E2E pelo Instagram/Zernio.

### S5 — Evoluções adiadas

- remarcação e cancelamento pelo Agent;
- múltiplos serviços na mesma conversa;
- buffers, capacidade e recursos;
- unidades;
- adapters GiroBox/calendários;
- lembretes e notificações.

## Definições ainda pendentes para S4+

- antecedência mínima e horizonte máximo;
- política para feriados;
- status posteriores (`completed` e `no_show`) e quem os altera;
- se pedidos recebidos fora do horário de atendimento da IA poderão consultar a
  agenda mesmo assim;
- critério de seleção quando vários profissionais estiverem disponíveis.
