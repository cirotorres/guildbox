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

## Agenda conversacional

Desde a spec 0009 a agenda conversacional tem **um único motor**: o
especialista V2, descrito em [SCHEDULING_AGENT_V2.md](SCHEDULING_AGENT_V2.md).
A V1 (rascunho `AppointmentDraft` conduzido por parser/regex, extractor por
modelo pequeno e `SCHEDULING_ENGINE_VERSION`) foi removida; a tabela
`appointment_drafts` continua no schema até uma spec própria da agenda decidir.

Quem decide que a mensagem é de agenda é o planner do roteador
(`route=scheduling`, `scheduling_signal.operation` = `create`, `status`,
`cancel` ou `info`); com `AGENT_ROUTER=tools`, o modelo principal chama
`open_scheduling`. Regras que continuam:

- `appointments_enabled=false` no Agent: pedidos operacionais recebem a
  mensagem fixa de agenda desligada e vão para atendimento humano; perguntas
  sobre como funciona (`info`) seguem para o conhecimento;
- a agenda nunca é simulada pelo modelo geral: reserva só nasce de slot real,
  validação de conflito e confirmação explícita do cliente;
- o Playground não reserva (responde com o guardrail de agenda).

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
- pipeline conversacional inicial antes do LLM geral (V1, removida na 0009);
- `AppointmentDraft` ativo por Conversation (V1; tabela mantida);
- agenda conversacional isolada por Agent via `appointments_enabled`;
- resolução de serviços agendáveis somente nas Bases associadas ao Agent;
- coleta simples de serviço, data, horário e escolha de opção;
- oferta de slots reais agrupados por período quando houver opções em mais de
  um turno;
- confirmação explícita obrigatória;
- criação de `Appointment` com `source=agent`, `customer_id`,
  `conversation_id`, `created_by_agent_id` e `confirmation_message_id`;
- resposta final entregue pelo outbox normal do canal.

## Como testar

Com um Agent ativo em um Channel, `appointments_enabled=true` e a Base demo
associada, envie "Quero agendar corte de cabelo amanhã à tarde", escolha uma
opção ("1") e confirme ("sim"). A reserva aparece em `/app/agendamentos` com
origem `agent`. O teste automatizado equivalente é
`tests/test_conversation_pipeline.py::test_pipeline_books_appointment_with_v2_and_planner`.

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
