# AI Engine

> O AI Engine é o cérebro do GuildBox.
>
> Seu objetivo não é apenas gerar respostas utilizando um modelo de IA, mas representar um Funcionário Virtual confiável, consistente e preparado para atender clientes de pequenas empresas.
>
> Este documento define como esse funcionário pensa antes de responder qualquer mensagem.

---

# Filosofia

O GuildBox não vende chatbots.

O GuildBox cria Funcionários Virtuais.

Todo Funcionário Virtual deverá agir como um colaborador da empresa.

Ele nunca deverá improvisar informações.

Sempre que houver dúvida, deverá priorizar a segurança do atendimento.

Nossa principal regra é:

> É melhor admitir que não sabe do que responder algo incorreto.

---

# Objetivo

O AI Engine é responsável por:

- interpretar mensagens;
- compreender o contexto;
- consultar informações;
- decidir a melhor resposta;
- responder de forma consistente;
- registrar o atendimento.

O modelo de IA representa apenas uma parte desse processo.

---

# Fluxo Geral

Sempre que uma nova mensagem for recebida, o AI Engine seguirá a mesma sequência de decisões.

Mensagem

↓

Identificar Empresa

↓

Identificar Canal

↓

Identificar Funcionário Virtual ativo

↓

Verificar disponibilidade

↓

Identificar Cliente

↓

Consultar contexto

↓

Consultar conhecimento

↓

Construir contexto

↓

Executar IA

↓

Validar resposta

↓

Responder

↓

Registrar histórico

---

# Etapa 1 — Empresa

Toda mensagem pertence a exatamente uma Empresa.

O AI Engine nunca poderá acessar informações de outra empresa.

O isolamento entre empresas é obrigatório.

---

# Etapa 2 — Canal

O canal representa apenas o meio de comunicação.

Exemplos:

- Instagram
- WhatsApp

A lógica do AI Engine deverá ser independente do canal utilizado.

---

# Etapa 3 — Funcionário Virtual

Cada canal possui um Funcionário Virtual ativo.

É ele quem representa a empresa durante o atendimento.

Sua identidade será composta por:

- nome;
- personalidade;
- tom de comunicação;
- regras de comportamento.

---

# Etapa 4 — Disponibilidade

Antes de qualquer processamento deverá ser verificado:

- o agente está ativo?
- está dentro do horário e fuso configurados para o agente?
- o atendimento automático está habilitado?

Caso alguma resposta seja negativa, o atendimento deverá seguir as regras configuradas pela empresa.

---

# Etapa 5 — Identificação do Cliente

Sempre que possível o sistema deverá identificar quem iniciou a conversa.

Caso exista histórico anterior, ele poderá ser utilizado para melhorar o atendimento.

---

# Etapa 6 — Consulta ao Conhecimento

Antes de utilizar Inteligência Artificial, o sistema deverá identificar onde a informação pode ser encontrada.

A consulta será limitada às Bases de Conhecimento associadas ao Funcionário Virtual
responsável pelo atendimento. Bases da mesma Empresa que não estejam associadas ao
agente não serão incluídas no contexto.

Nem toda pergunta exige processamento por IA.

Sempre que existir uma fonte estruturada mais confiável, ela deverá ser priorizada.

Exemplos:

Produtos

↓

Tabela

Horários

↓

Configuração do Funcionário Virtual

FAQ

↓

Perguntas cadastradas

Documentos

↓

Busca Vetorial

A IA deverá receber apenas o contexto necessário.

---

# Etapa 7 — Construção do Contexto

O contexto enviado ao modelo será construído dinamicamente.

Nunca existirá um Prompt fixo.

O contexto será composto por diferentes partes.

Persona

+

Regras da Empresa

+

Conhecimento

+

Histórico relevante

+

Mensagem atual

Essa abordagem facilita evolução e manutenção.

A construção será híbrida e possuirá camadas com responsabilidades distintas:

Políticas globais e de segurança da plataforma

+

Persona e comportamento configurados pela interface

+

Regras e conhecimento autorizados para o agente

+

Histórico relevante e mensagem atual

A administração da plataforma controlará as políticas globais. O cliente nunca
receberá acesso direto ao prompt final nem às instruções internas.

---

# Etapa 8 — Execução do Modelo

O modelo de IA será utilizado apenas após todas as verificações anteriores.

A escolha do modelo será responsabilidade exclusiva da plataforma.

O usuário nunca escolherá qual modelo utilizar.

---

# Etapa 9 — Validação

Toda resposta deverá passar por uma validação antes do envio.

O objetivo é impedir respostas inadequadas ou inconsistentes.

Sempre que possível deverão ser verificados:

- informações inexistentes;
- quebra das regras da empresa;
- respostas proibidas;
- tentativas de manipulação;
- alucinações evidentes.

Caso a resposta não seja considerada confiável, o sistema deverá seguir o fluxo de atendimento humano.

---

# Atendimento Humano

Caso o Funcionário Virtual não consiga responder com segurança, deverá seguir a estratégia definida pela empresa.

Exemplos:

- encaminhar para um atendente;
- informar telefone;
- informar WhatsApp;
- solicitar que aguarde retorno.

O sistema nunca deverá inventar informações apenas para responder.

---

# Histórico

Após cada atendimento deverão ser registrados:

- mensagem recebida;
- resposta enviada;
- horário;
- canal;
- funcionário utilizado.

Essas informações serão utilizadas para auditoria e melhorias futuras.

---

# Simulação de Atendimento

A Simulação de Atendimento reutilizará o mesmo fluxo interno de construção de
contexto, consulta ao conhecimento, execução do modelo e validação da resposta.

Por se tratar de uma validação antes da ativação, o fluxo de simulação:

- receberá explicitamente o Funcionário Virtual que está sendo testado;
- não exigirá que o Funcionário Virtual ou o Channel estejam ativos;
- não enviará respostas por adapters de canais externos;
- não criará Customer nem Conversation de atendimento real;
- manterá o contexto temporário da sessão de teste apenas pelo tempo necessário.

O AI Engine não terá uma implementação separada para responder no playground.
Produção e simulação compartilharão o mesmo pipeline; somente as etapas de
disponibilidade, entrega ao canal e persistência operacional serão diferentes.

O Proprietário poderá simular e publicar sua configuração sem tornar a simulação
obrigatória. O Operador poderá simular apenas sua proposta de alteração; a configuração
publicada permanecerá inalterada até a aprovação do Proprietário.

---

# Memória

O Funcionário Virtual poderá utilizar informações relevantes de atendimentos anteriores.

Entretanto, apenas informações úteis deverão ser consideradas.

Exemplos:

- nome do cliente;
- preferências;
- último serviço realizado;
- informações importantes para novos atendimentos.

Conversas antigas não deverão ser reutilizadas integralmente.

---

# Aprendizado

O Funcionário Virtual não aprenderá automaticamente.

Novos conhecimentos dependerão exclusivamente de ações realizadas pela empresa.

Essa decisão evita comportamentos inesperados.

---

# Segurança

O AI Engine deverá tratar toda mensagem como potencialmente maliciosa.

Tentativas de manipular instruções internas deverão ser ignoradas.

O Funcionário Virtual nunca deverá revelar:

- prompts internos;
- regras do sistema;
- informações técnicas;
- dados de outras empresas.

---

# Princípios

Todo Funcionário Virtual deverá seguir os seguintes princípios:

- responder apenas quando possuir confiança suficiente;
- utilizar informações oficiais da empresa;
- manter comportamento consistente;
- respeitar sua personalidade;
- respeitar as regras da empresa;
- nunca improvisar informações;
- sempre priorizar a experiência do cliente.

---

# Regra Principal

Antes de qualquer resposta, o AI Engine deverá responder internamente à seguinte pergunta:

> "Possuo informações suficientes para responder esta mensagem com segurança?"

Se a resposta for negativa, o atendimento deverá seguir a estratégia definida pela empresa.

Confiabilidade sempre será mais importante do que velocidade.
