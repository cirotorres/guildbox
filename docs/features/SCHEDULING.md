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

> Evolução planejada: a V1 descrita neste documento continua ativa. A nova
> estratégia do especialista dedicado está registrada em
> [SCHEDULING_AGENT_V2.md](SCHEDULING_AGENT_V2.md) e será ligada por flag em um
> ciclo posterior.

Perguntas informativas sobre agenda não são tratadas como pedido de marcação.
Ex.: “Vocês trabalham com agendamento ou ordem de chegada?” deve ser respondida
pela Base de Conhecimento. Pedido operacional exige intenção mais clara, como
“quero agendar”, “pode marcar um horário?” ou “consegue fazer um agendamento
para mim?”.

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

## Fronteira para GiroBox

A conversa de agendamento roda como capability do `agent_runtime`. Hoje ela
consulta e grava no domínio interno do GuildBox. Para integração futura com o
GiroBox, a fronteira recomendada é manter o mesmo payload canônico e criar um
adapter responsável por:

- mapear `service_id` GuildBox para serviço externo;
- mapear `professional_id` GuildBox para profissional/recurso externo;
- consultar disponibilidade no provedor externo quando configurado;
- criar a reserva externa de forma idempotente;
- persistir no GuildBox o snapshot e a referência externa;
- reconciliar cancelamentos, remarcações e falhas.

O Agent nunca deve receber IDs externos como autoridade. Ele conversa em termos
humanos; o backend resolve IDs internos e o adapter traduz para o provedor.

## Scheduling Core interno

O primeiro isolamento do core já está aplicado em módulos com responsabilidades
mais claras:

- `backend/app/agent_runtime/scheduling.py`: capability ligada ao Agent Runtime.
  Decide se Valentino, ou qualquer outro Funcionário Virtual, tem o poder de
  agenda habilitado.
- `backend/app/scheduling/core.py`: fachada oficial da agenda conversacional.
  O restante do sistema deve chamar esta camada, não a implementação interna.
- `backend/app/scheduling/policy.py`: políticas puras de detecção e guardrails.
  Não acessa banco, não chama LLM e não cria reservas. Deve conhecer apenas
  perguntas informativas sobre agenda, não perguntas gerais da empresa.
- `backend/app/scheduling/types.py`: contratos internos compartilhados, como o
  resultado de uma resposta de agenda e a extração operacional de campos.
- `backend/app/scheduling/drafts.py`: sessão do rascunho conversacional. Abre,
  salva estados intermediários e conclui `AppointmentDraft`.
- `backend/app/scheduling/parser.py`: parser determinístico de mensagens. Extrai
  data, horário, período, opção escolhida, confirmação, cancelamento e cortesia;
  também aplica o extractor LLM opcional como enriquecimento sem autoridade.
- `backend/app/scheduling/responses.py`: mensagens determinísticas do fluxo. Hoje
  são versionadas no backend; futuramente podem receber overrides por
  Company/Agent.
- `backend/app/scheduling/resolver.py`: resolução de entidades da conversa.
  Aplica serviço, data, período, horário, profissional e opção ofertada ao
  rascunho sem persistir. A resolução de serviço é genérica: compara o texto do
  cliente com nome, descrição, categoria e observações dos serviços agendáveis,
  sem regras específicas por nicho.
- `backend/app/scheduling/confirmation.py`: confirmação transacional. Converte
  o rascunho selecionado em `AppointmentCreateCommand`, trata conflito e conclui
  o `AppointmentDraft`.
- `backend/app/scheduling/extractor.py`: extractor opcional por modelo pequeno.
  Ele sugere campos em JSON, mas não tem autoridade transacional.
- `backend/app/scheduling/slots.py`: seleção, filtro por período/profissional e
  serialização de slots oferecidos no rascunho.
- `backend/app/scheduling/conversation.py`: motor atual do fluxo guiado,
  rascunho, slots, confirmação e mensagens determinísticas.
- `backend/app/scheduling/service.py`: regra transacional de agenda,
  disponibilidade, conflito e criação real.
- `backend/app/scheduling/repository.py`: consultas e persistência do domínio.

Essa separação permite que o GuildBox continue usando um agente híbrido no
canal, como o Valentino, enquanto a agenda nasce como capability precificável e
reutilizável. No futuro, o `core.py` pode expor o mesmo contrato para um produto
isolado de agenda ou para um adapter GiroBox sem fazer o AI Engine geral
simular reservas.

Os módulos puros do core são protegidos por testes unitários em
`backend/tests/test_scheduling_core_units.py`. Eles cobrem parsing, seleção de
slots, resolução de entidades, mensagens, sessão de draft e confirmação com
mocks simples. Os testes E2E de conversa continuam em
`backend/tests/test_conversation_pipeline.py`.

## Pipeline prevista

Antes de detectar intenção de agenda, o pipeline verifica se o Agent atual está
com `appointments_enabled=true`. Se estiver desligado, nenhuma etapa abaixo é
executada.

1. detectar a intenção `appointment.create` ou cheiro forte de operação de
   agenda;
2. abrir ou recuperar um `AppointmentDraft` da Conversation;
3. resolver o serviço somente nas bases associadas ao Agent, aceitando número,
   nome ou descrição natural quando houver confiança suficiente;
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

Quando a descrição do cliente combina com mais de um serviço, o Agent não
escolhe por impulso. Ele apresenta uma lista numerada das opções parecidas e
continua o rascunho após o cliente responder pelo número, nome ou descrição mais
específica. Exemplo genérico:

```text
Cliente: "quero o atendimento inicial"
Agent: "Encontrei mais de uma opção parecida..."
1. Plano inicial
2. Consulta inicial
```

## Guardrail anti-simulação

Agendamento não pode ser simulado pelo AI/RAG geral. Quando a mensagem parece
uma operação de agenda, o runtime mantém a conversa dentro da capability de
agenda. Se conseguir extrair serviço/data/horário, consulta slots reais; se
faltar informação, pergunta pelo dado ausente; se a agenda estiver desligada,
chama atendimento humano.

O primeiro extractor implementado é determinístico e gera internamente uma
estrutura equivalente a:

```json
{
  "looks_like_operation": true,
  "target_date": "2026-07-30",
  "preferred_time": "15:00",
  "preferred_period": "tarde",
  "selected_index": null,
  "is_confirmation": false,
  "is_cancel": false
}
```

Um extractor futuro com modelo pequeno pode produzir o mesmo formato, mas não
terá autoridade para criar reservas. A criação continua passando por validação
de serviço, profissional, slot real, conflito e transação no banco.

## Extractor opcional por modelo pequeno

O backend já possui um extractor opcional em
`backend/app/scheduling/extractor.py`. Ele fica desligado por padrão e pode ser
habilitado com:

```env
APPOINTMENT_EXTRACTOR_ENABLED=true
APPOINTMENT_EXTRACTOR_MODEL=qwen3.5:4b
APPOINTMENT_EXTRACTOR_CONFIDENCE_THRESHOLD=0.70
```

Esse modelo recebe a mensagem e a data atual, devolvendo somente JSON com
campos como `service_text`, `date_text`, `time_text`, `period` e
`confirmation`. O texto extraído é usado apenas para enriquecer o parser
determinístico. Se o JSON vier inválido, a confiança for baixa ou o provider
falhar, o fluxo ignora a sugestão e segue pelas regras locais.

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
- escolha de serviço por número quando o Agent apresentou opções parecidas;
- descrição natural de serviço quando houver correspondência clara em nome,
  categoria, descrição ou observações;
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

Cancelamentos explícitos durante um rascunho ativo têm prioridade sobre o
fallback genérico de clarificação. Frases como “quero cancelar o agendamento” ou
“não quero continuar com o agendamento” devem encerrar a tentativa em aberto, não
perguntar se o cliente quer agendar, falar com humano ou tirar dúvida.

Linguagem atual:

- o pipeline usa textos determinísticos, mas com tom conversacional;
- as respostas explicam quando consultam a agenda real;
- confirmação orienta o cliente a responder explicitamente;
- handoff e indisponibilidade evitam afirmar que algo foi marcado sem validação.

Limites atuais:

- extractor por modelo pequeno existe como recurso opcional e desligado por
  padrão;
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
- seguir refinando linguagem do pipeline de agenda com base em conversas reais;
- mensagens de reoferta quando o horário fica indisponível;
- sinais visuais do draft na tela da conversa, se necessário.
- configurar mensagens rápidas por Company/Agent para cumprimentos, saída e
  pequenas cortesias.

### S5 — Evoluções adiadas

- remarcação e cancelamento pelo Agent;
- memória resumida do cliente por Customer/Company, incluindo últimas conversas,
  preferências explícitas e agendamentos associados;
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
