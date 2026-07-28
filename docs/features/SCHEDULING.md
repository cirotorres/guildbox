# GuildBox — Agendamentos

Este documento concentra o contrato funcional da agenda. Estado geral e
sequência ficam em [../STATE.md](../STATE.md) e [../ROADMAP.md](../ROADMAP.md).

## Decisão central

O LLM conduz a conversa, mas não grava um agendamento diretamente. Ele produz
uma intenção e campos candidatos. O backend resolve IDs pertencentes à Company,
consulta disponibilidade, exige confirmação explícita e executa um comando
idempotente.

Agenda conversacional é um recurso configurável por Agent. Por padrão,
`appointments_enabled=false`; assim, empresas ou Funcionários Virtuais que não
trabalham com reservas continuam no fluxo normal de conhecimento/LLM, mesmo que
o cliente use termos como “agendar”, “marcar” ou “horário”. Para habilitar, o
Owner deve ligar “Habilitar agendamentos por conversa” no cadastro/edição do
Funcionário Virtual ou enviar `appointments_enabled=true` em `POST/PATCH
/agents`.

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

Antes de detectar intenção de agenda, o pipeline verifica se o Agent atual está
com `appointments_enabled=true`. Se estiver desligado, nenhuma etapa abaixo é
executada.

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

## Entregas concluídas — S0 a S4 inicial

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
- migration de auditoria `b52e8f1a7c30`;
- pipeline conversacional inicial antes do LLM geral;
- `AppointmentDraft` ativo por Conversation;
- agenda conversacional isolada por Agent via `appointments_enabled`;
- resolução de serviços agendáveis somente nas Bases associadas ao Agent;
- coleta simples de serviço, data, horário e escolha de opção;
- oferta de slots reais agrupados por período quando houver opções em mais de
  um turno;
- confirmação explícita obrigatória;
- criação de `Appointment` com `source=agent`, `customer_id`,
  `conversation_id`, `created_by_agent_id` e `confirmation_message_id`;
- resposta final entregue pelo outbox normal do canal.

## S4 inicial — como testar

Com um Agent ativo em um Channel e a Base demo associada, envie mensagens como:

```text
Quero agendar corte de cabelo amanhã
```

O Agent deve oferecer opções. Depois responda:

```text
Pode ser a primeira opção
```

Em seguida confirme:

```text
Sim, pode confirmar
```

Ao concluir, a reserva aparece em `/app/agendamentos` com origem `agent`.

O parser inicial entende:

- intenção por termos como agendar, marcar, reservar, horário e disponibilidade;
- datas simples: hoje, amanhã, dias da semana e `dd/mm`;
- horários no formato `08h`, `08:00`;
- horários no formato `8 horas`;
- períodos simples: manhã, tarde e noite;
- escolha por número da opção; termos como primeira, segunda e terceira também
  são aceitos;
- preferência por profissional, preservada no rascunho da conversa;
- confirmação por termos como sim, confirmo, pode confirmar e fechado;
- desistência por termos como “não quero mais”, “desistir”, “cancelar”,
  “deixa pra lá”, “esquece” e “quero falar de outra coisa”.

## S4.1 — política conversacional aplicada

O backend centraliza a condução da agenda para evitar que cada resposta dependa
de improviso do LLM.

Quando o cliente pede disponibilidade sem período específico, o Agent mostra uma
vitrine curta por turno:

- manhã;
- tarde;
- noite, se houver horário.

Isso evita o problema de listar somente os primeiros horários cronológicos do
dia e esconder opções da tarde. Quando o cliente informa um período, como “de
tarde”, o rascunho passa a filtrar as próximas ofertas por esse período. Quando
informa horário explícito, como “8 horas” ou “15h”, esse horário substitui o
período anterior.

Preferência de profissional também fica preservada no `AppointmentDraft`. Se o
cliente disser apenas “com Ana” ou “com Rafael” e existir mais de um horário
possível, o Agent reoferece opções filtradas para esse profissional. Para
confirmar uma opção, o cliente pode responder pelo número, horário ou
profissional quando a escolha for inequívoca.

Se existir um rascunho ativo e o cliente enviar apenas cumprimento ou cortesia,
como “Olá tudo bem?”, o Agent não reoferece os slots automaticamente. Ele lembra
que existe um agendamento em andamento e orienta o cliente a escolher uma opção,
continuar ou responder “não quero mais” para cancelar.

Se o cliente fugir do tema durante um rascunho ativo, por exemplo perguntando
sobre endereço, preço de outro assunto ou qualquer tema sem relação com a
marcação, o Agent pausa o fluxo e pede uma decisão explícita. Ele não cancela
sozinho e também não mistura a resposta geral com a marcação em aberto. A saída
segura é o cliente confirmar com algo como “sim, cancelar”; a partir da próxima
mensagem, a Conversation volta ao atendimento geral.

Se o cliente desistir, o rascunho é marcado como `cancelled`. A próxima mensagem
da mesma Conversation volta ao fluxo normal de atendimento, incluindo respostas
por conhecimento/LLM quando não houver nova intenção de agenda.

Limites atuais:

- não usa LLM extractor ainda;
- não interpreta períodos vagos como “fim da tarde”;
- não remarca nem cancela pela conversa;
- Playground segue efêmero e não cria reservas.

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

### S4.2 — Refinos de conversa e validação real

- testar E2E pelo Instagram/Zernio;
- preview de agenda no Playground sem persistir reserva;
- mensagens de reoferta quando o horário fica indisponível;
- sinais visuais do draft na tela da conversa, se necessário.
- configurar mensagens rápidas por Company/Agent para cumprimentos, saída e
  pequenas cortesias.

### S5 — Evoluções adiadas

- remarcação e cancelamento pelo Agent;
- memória resumida do cliente por canal externo, incluindo últimas conversas e
  agendamentos associados;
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
