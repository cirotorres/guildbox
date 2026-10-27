# Scheduling Agent V2

Este documento registra a nova estratégia de agenda do GuildBox: um agente
especialista e interno, sem “cara” pública própria, que assume temporariamente a
conversa quando o assunto vira agendamento.

## Por que criar uma V2?

A V1 nasceu como uma capability do Funcionário Virtual principal. Ela funciona
como prova de conceito, mas mistura muitos papéis no mesmo turno:

- atendimento geral;
- busca em FAQ/regras/documentos;
- classificação de intenção;
- coleta de dados de agenda;
- criação transacional do agendamento.

Na V2, o Funcionário Virtual principal, como Valentino, não precisa conduzir o
agendamento inteiro. Ele apenas detecta que o cliente quer agendar e transfere o
controle para o especialista.

## Modelo mental

```txt
Cliente
  ↓
Funcionário Virtual principal
  ↓ intenção forte de agendamento
Scheduling Agent V2 assume a conversa
  ↓ coleta dados, consulta disponibilidade e confirma
Agenda GuildBox ou adapter externo
  ↓ concluído/cancelado/abandonado
Controle volta ao Funcionário Virtual principal
```

O cliente não precisa ver outro avatar ou outro funcionário. Internamente, a
conversa passa a ter um “controlador atual”.

## Responsabilidades do Scheduling Agent

O Scheduling Agent V2 deve:

- responder apenas sobre marcação, remarcação, cancelamento e consulta segura de
  disponibilidade;
- responder informações diretamente ligadas ao agendamento, como preço, duração
  e descrição curta dos serviços/reserváveis disponíveis;
- coletar o mínimo necessário para a reserva;
- pedir confirmação antes de criar;
- nunca confirmar se o host não criou o agendamento;
- nunca inventar disponibilidade;
- nunca revelar dados de outros clientes ou de outros agendamentos;
- entender quando o cliente mudou de assunto e perguntar se deve cancelar a
  tentativa aberta;
- devolver o controle ao agente principal ao finalizar.

## Responsabilidades do host

O host, GuildBox ou GiroBox no futuro, deve:

- persistir a sessão;
- fornecer serviços/reserváveis disponíveis;
- consultar slots reais;
- criar, cancelar ou remarcar reservas de forma transacional;
- registrar histórico e auditoria;
- enviar mensagens pelo canal externo.

O Scheduling Agent decide a próxima resposta e a ação desejada, mas não grava
agenda diretamente.

## Contrato inicial no código

A estrutura inicial fica em:

```txt
backend/app/scheduling/agent_v2/
  __init__.py
  core.py
  adapters.py
  prompts.py
  sessions.py
  types.py
```

Arquivos principais:

- `types.py`: estados, ações e memória mínima da sessão;
- `prompts.py`: system prompt próprio do especialista;
- `core.py`: fachada `start_or_continue` (motor único desde a spec 0009).
- `sessions.py`: persistência da sessão V2 e controle de abertura/fechamento.
- `adapters.py`: contratos host-agnostic e adapter inicial para a agenda interna
  do GuildBox.

## Persistência da sessão

A migration `a8d2f4b9c701_scheduling_agent_sessions.py` cria:

```txt
scheduling_agent_sessions
```

Campos principais:

- `conversation_id`: conversa que foi transferida temporariamente para agenda;
- `customer_id`: cliente atendido;
- `owner_agent_id`: Funcionário Virtual principal que entregou o controle;
- `status`: `collecting`, `offering_slots`, `awaiting_confirmation`,
  `completed`, `cancelled`, `abandoned` ou `needs_human`;
- `memory`: JSONB com dados coletados e opções ofertadas;
- `last_message_id`: última mensagem que movimentou a sessão;
- `turn_count`: número de turnos do especialista;
- `expires_at`: limite para evitar sessão aberta indefinidamente;
- `completed_appointment_id`: reserva criada quando houver conclusão.

Existe um índice único parcial que permite somente uma sessão ativa por
`conversation_id` enquanto o status estiver em coleta, oferta de horários ou
aguardando confirmação.

## Adapter GuildBox

O adapter `GuildBoxSchedulingAdapter` é a ponte entre o especialista V2 e a
agenda interna atual. Ele expõe contratos neutros:

- `list_reservable_items()`: retorna serviços/itens reserváveis;
- `list_slots(service_id, target_date, professional_id?, limit?)`: consulta
  horários reais;
- `create_reservation(request)`: cria a reserva confirmada usando o comando
  transacional atual;
- `reservation_request(...)`: monta um pedido seguro com cliente, conversa,
  agente principal e mensagem de confirmação.

Proteção importante: criação originada por agente continua usando
`AppointmentCreateCommand` com `source=agent`, exigindo conversa, cliente, agente
e mensagem inbound explícita de confirmação. O especialista não confirma nada
sozinho; ele pede uma ação ao host, e o host valida antes de gravar.

Na V2, a confirmação usa o `id` da mensagem inbound como `idempotency_key`. Isso
é importante para webhooks: se a mesma confirmação for processada novamente, a
camada transacional tem uma chave estável para evitar duplicidade de reserva.

## Variáveis preparadas

```env
SCHEDULING_AGENT_V2_PROVIDER=ollama
SCHEDULING_AGENT_V2_MODEL=qwen3.5:4b
SCHEDULING_AGENT_V2_BASE_URL=
SCHEDULING_AGENT_V2_API_KEY=
SCHEDULING_AGENT_V2_TIMEOUT_SECONDS=10
SCHEDULING_AGENT_V2_MAX_TURNS=12
SCHEDULING_AGENT_V2_SESSION_TTL_MINUTES=30
```

`SCHEDULING_ENGINE_VERSION` foi removida na spec 0009: a V2 é sempre o motor.
Atenção: `qwen3.5:4b` (default de `SCHEDULING_AGENT_V2_MODEL`) não existe no
Ollama Cloud de desenvolvimento; sem um modelo válido a V2 usa a decisão
determinística segura.

## Entrada pelo roteador

A V2 é o único motor de agenda (spec 0009). Ela só age quando o roteador
decide a rota `scheduling` (planner, `AGENT_ROUTER=llm`) ou quando o modelo
principal chama `open_scheduling` (`AGENT_ROUTER=tools`); não há mais
detectores de entrada por regex nem `SCHEDULING_ENGINE_VERSION`.

Com a decisão do planner (`context.planner`), a capability:

1. `operation=info` → devolve `None` e o runtime responde pelo conhecimento;
2. `appointments_enabled=false` → mensagem fixa de agenda desligada e handoff;
3. recupera ou abre a `scheduling_agent_session` da conversa;
4. preenche a memória com o `scheduling_signal` (`service_text` →
   serviço do catálogo, `date_text` → data, `period`, `time_text`);
5. `operation=cancel` → busca e cancela agendamento confirmado com
   confirmação explícita; `operation=status` → lista agendamentos do cliente;
6. seleção de horário ofertado e confirmação por texto curto ("1", "sim")
   continuam determinísticas (validação contra a memória, não roteamento);
7. chama `start_or_continue` para o especialista responder;
8. força consulta de slots reais quando a memória já tem serviço e data;
9. atualiza ou fecha a sessão conforme o estado retornado.

O especialista usa o modelo configurado em `SCHEDULING_AGENT_V2_*`
(`provider.chat` com `system` + contrato); se o modelo estiver indisponível,
sem chave ou retornar payload inválido, a V2 volta para uma resposta
determinística segura e mantém a sessão controlada.

## Decisão estruturada por modelo

O `start_or_continue` da V2 agora segue esta ordem:

1. monta um prompt próprio do Scheduling Agent V2, sem herdar o prompt do
   Funcionário Virtual principal;
2. envia contexto estruturado: empresa, canal, data local atual, timezone,
   estado da sessão, memória, serviços disponíveis e slots disponíveis;
3. exige JSON com `answer`, `state`, `action`, `needs_human`,
   `should_return_control`, `warnings` e `payload`;
4. valida `state` e `action` contra os enums internos;
5. se a validação falhar, usa fallback determinístico com warning
   `scheduling_v2_model_fallback`.

Quando a ação validada é `offer_slots`, o runtime já executa uma consulta segura
no `GuildBoxSchedulingAdapter`, desde que o `payload` tenha `service_id` e
`target_date`. A resposta do modelo não é usada para inventar disponibilidade:
os horários enviados ao cliente são sempre os retornados pelo adapter.

Os slots ofertados ficam persistidos em `scheduling_agent_sessions.memory` como
`offered_slots`. Quando a sessão está em `offering_slots`, respostas simples do
cliente como número da opção, horário ou profissional podem ser resolvidas sem
chamar o modelo novamente. Nesse caso, a V2 grava `selected_slot`, muda para
`awaiting_confirmation` e pede uma confirmação explícita.

Importante: a lista exibida ao cliente e a lista persistida precisam ser a mesma
amostra de slots. Se o cliente vê oito opções, as oito opções ficam em
`offered_slots`; assim respostas como “quero com Rafael às 13:45” conseguem
apontar para a opção correta. Quando a mensagem cita profissional e horário, o
backend prioriza a combinação dos dois antes de aceitar apenas o horário.
Cada slot ofertado também carrega o nome do serviço/reservável, para que a
mensagem de confirmação recapitule serviço, data, hora e profissional antes da
criação.

Para linguagem natural menos óbvia, o modelo pode retornar `action=select_slot`.
O backend só aceita essa seleção se o payload apontar para um slot que já exista
em `offered_slots` por `option`, `starts_at`, `professional_id` ou
`professional_name`. Assim o agente conversa de forma mais natural, mas continua
sem poder escolher horário inventado.

Quando a sessão está em `awaiting_confirmation`, uma confirmação direta do
cliente como “sim, pode confirmar” é resolvida sem chamar o modelo. Para
confirmações mais naturais, o modelo também pode retornar
`action=create_appointment`, mas o backend só executa se já existir
`selected_slot` validado na memória e a sessão estiver oficialmente em
`awaiting_confirmation`. A reserva é criada pelo
`GuildBoxSchedulingAdapter`; em sucesso, a sessão fecha como `completed` e guarda
`completed_appointment_id`.

Se a criação falhar ou o slot não tiver todos os dados necessários, a V2 não
finge sucesso: ela move a conversa para `needs_human` e devolve o controle para
atendimento humano conferir a reserva.

## Cancelamento de agendamento confirmado

A V2 diferencia dois cancelamentos:

- cancelar uma tentativa aberta de agendamento, quando o cliente ainda está
  escolhendo serviço/data/horário;
- cancelar um agendamento já confirmado, quando o cliente diz algo como “quero
  cancelar meu agendamento”.

Para cancelamento real, o backend não confia no modelo para mudar status. O
fluxo seguro é:

1. buscar apenas agendamentos confirmados futuros do mesmo cliente da conversa;
2. se não encontrar, chamar atendimento humano;
3. se encontrar um, recapitular serviço, data, hora e profissional;
4. se encontrar vários, listar opções para o cliente escolher;
5. cancelar somente após confirmação explícita, como “sim, cancelar”;
6. mudar o status para `cancelled` pelo adapter host.

O agente nunca revela dados de outros clientes e não cancela agendamento sem
confirmação.

## Consulta de agendamentos confirmados

A V2 também responde perguntas do próprio cliente sobre reservas futuras, como:

- “quais agendamentos eu tenho?”;
- “tenho algum horário marcado?”;
- “ver meus agendamentos”;
- “deu certo meu agendamento?”.

Nesses casos, o runtime direciona a mensagem para o Scheduling Agent V2, consulta
somente agendamentos confirmados futuros vinculados ao cliente da conversa e
recapitula serviço, data, hora e profissional. Se existir mais de um
agendamento, a resposta lista as próximas opções sem revelar qualquer dado de
outros clientes.

Além do atalho determinístico, o contrato do modelo também pode retornar
`action=list_appointments`. O host executa essa ação com o mesmo adapter seguro,
substituindo respostas genéricas como “vou verificar seus agendamentos” pela
listagem real, quando houver.

Se nenhum agendamento futuro for encontrado, o agente informa isso de forma
segura e oferece chamar atendimento humano, mas não faz handoff automaticamente.
Cancelamento continua sendo um fluxo separado: perguntas de consulta não mudam o
status da reserva.

## Normalização antes/depois do modelo

O modelo ajuda na conversa, mas o backend organiza os dados operacionais. Antes
de chamar o modelo, o runtime tenta extrair sinais seguros da mensagem:

- serviço/reservável, por nome ou termo distintivo;
- datas relativas ou curtas, como “amanhã”, “quarta-feira”, “dia 05” ou
  “05/08/2026”;
- período: manhã, tarde ou noite;
- horário aproximado, quando informado.

Esses dados ficam em `scheduling_agent_sessions.memory`, incluindo `service_id`,
`service_name`, `target_date`, `preferred_period` e `preferred_time`.

O catálogo enviado ao especialista inclui, quando disponível, descrição, modo de
preço, valor, moeda e duração. Assim, perguntas como “quanto custa o corte?” ou
“quanto tempo demora?” podem ser respondidas dentro do fluxo de agenda sem
devolver o cliente ao agente principal.

Depois da resposta do modelo, o host ainda pode corrigir o rumo: se a memória já
tiver `service_id` e `target_date`, a V2 troca uma resposta genérica por
`offer_slots` e consulta disponibilidade real no adapter. Na prática, isso evita
loops como o cliente já ter dito “combo, dia 05, pela tarde” e o agente continuar
pedindo a data completa.

Quando existe `preferred_period`, os slots retornados pelo adapter são filtrados
antes de serem enviados ao cliente. O modelo não escolhe nem inventa horários:
ele pode conduzir a conversa, mas a agenda real é sempre decidida pelo host.

Quando existe `preferred_time`, como “às 17h”, a V2 consulta uma janela maior de
slots e tenta encontrar exatamente aquele horário. Se não existir horário exato,
ela informa isso ao cliente e oferece alternativas reais próximas, em vez de
repetir a mesma lista como se a pergunta não tivesse sido entendida.

Se o período pedido não tiver slots, mas o mesmo dia tiver disponibilidade em
outros períodos, a V2 informa isso e oferece alternativas reais. Isso evita o
beco sem saída “não encontrei à tarde” quando ainda existem horários de manhã ou
à noite.

## Próximas etapas planejadas

1. Criar persistência de sessão V2 ou adaptar `appointment_drafts` com campo de
   versão. **Concluído com tabela própria `scheduling_agent_sessions`.**
2. Criar um adapter GuildBox para disponibilidade e criação de agendamento.
   **Concluído com `GuildBoxSchedulingAdapter`.**
3. Fazer o runtime alternar o controle para a V2 quando a flag estiver ligada.
   **Concluído; a V1 foi removida na spec 0009.**
4. Fazer o Scheduling Agent V2 produzir decisões estruturadas em JSON validado.
   **Concluído com provider dedicado e fallback seguro.**
5. Executar `offer_slots` pelo adapter GuildBox quando o payload for válido.
   **Concluído para consulta de horários reais.**
6. Persistir slots ofertados e interpretar a escolha do cliente.
   **Concluído.**
7. Permitir seleção natural de slot via `action=select_slot`, validada contra a
   memória. **Concluído.**
8. Criar reserva real após confirmação explícita, com idempotência por mensagem
   inbound. **Concluído.**
9. Normalizar serviço, data, período e forçar `offer_slots` quando a memória
   estiver suficiente. **Concluído.**
10. Adicionar testes de conversa simulada com cenários de sucesso, cancelamento,
   mudança de assunto e horário indisponível.
11. Depois, criar adapter GiroBox sem depender da interface do GuildBox.
