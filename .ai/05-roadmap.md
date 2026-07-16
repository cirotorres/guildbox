# Roadmap

> Este documento define a evolução planejada do GuildBox.
>
> Seu objetivo é manter o foco no MVP e evitar crescimento desordenado do produto.
>
> Novas funcionalidades deverão ser adicionadas apenas quando a fase atual estiver consolidada.

---

# Filosofia

O GuildBox será desenvolvido de forma incremental.

Cada fase deverá entregar valor real ao usuário.

Nunca implementaremos funcionalidades apenas porque poderão ser úteis no futuro.

A prioridade sempre será:

Estabilidade

↓

Experiência do usuário

↓

Novas funcionalidades

---

# Fase 1 — MVP

Objetivo:

Criar um Funcionário Virtual capaz de atender clientes pelo Instagram de forma confiável.

## Empresas

- Cadastro
- Login
- Recuperação de senha
- Gerenciamento da empresa

---

## Usuários

- Owner
- Operator

Permissões básicas.

---

## Canais

- Integração com Instagram
- Conexão da conta
- Ativar e desativar canal

---

## Funcionários Virtuais

- Criar
- Editar
- Ativar
- Pausar
- Excluir

Configuração de:

- personalidade
- tom de voz
- comportamento
- regras
- horário e fuso de atendimento
- comportamento fora do horário

Validação antes da ativação:

- Simular atendimento com o Funcionário Virtual
- Testar personalidade, regras e conhecimento configurados
- Ajustar a configuração e testar novamente antes de ativar

---

## Conhecimento

- Criar Bases de Conhecimento da Empresa
- Associar uma ou mais bases a cada Funcionário Virtual
- Compartilhar uma mesma base entre Funcionários Virtuais

Conteúdos iniciais:

- documentos
- FAQ
- produtos e serviços
- regras da empresa

---

## Atendimento

- Receber mensagens
- Responder Direct
- Registrar histórico
- Transferir para humano quando necessário

---

## Dashboard

- Conversas
- Funcionários
- Canais
- Empresa
- Configurações

---

## Fluxo de Ativação

Na Fase 1, a Simulação de Atendimento estará disponível ao final da configuração
e também na tela de detalhes do Funcionário Virtual.

O fluxo recomendado será:

Configurar Funcionário Virtual

↓

Salvar configuração

↓

Simular atendimento

↓

Ajustar ou ativar

A simulação será recomendada, mas não obrigatória, para não bloquear ativações
urgentes nem criar um estado adicional de aprovação no MVP.

Para Operators, a simulação utilizará a proposta de alteração. A publicação
continuará dependendo da aprovação do Owner.

---

# Objetivo da Fase 1

Validar que pequenas empresas conseguem utilizar um Funcionário Virtual para responder clientes.

Nenhuma funcionalidade deverá atrasar esta validação.

---

# Fase 2 — Consolidação

Objetivo:

Melhorar experiência e ampliar os canais de atendimento.

Funcionalidades previstas:

- WhatsApp
- melhorias de memória
- busca otimizada
- métricas
- histórico avançado
- melhorias na configuração dos agentes
- notificações
- relatórios básicos

---

# Monetização — Após Validação

A monetização será definida depois que o fluxo principal do MVP estiver validado.

Ela será dividida em:

- assinatura da plataforma, responsável por acesso e limites do plano;
- custeio do consumo de IA pelos Funcionários Virtuais.

O cliente não visualizará tokens ou detalhes técnicos do provedor. Stripe é a opção
planejada para pagamentos, mas sua integração não faz parte da Fase 1.

---

# Fase 3 — Inteligência

Objetivo:

Transformar o Funcionário Virtual em um colaborador mais inteligente.

Funcionalidades previstas:

- integração com GiroBox
- consulta de agenda
- consulta de preços
- consulta de estoque
- agendamentos
- respostas utilizando dados em tempo real
- melhorias no contexto
- analytics de atendimento

---

# Fase 4 — Plataforma

Objetivo:

Transformar o GuildBox em uma plataforma completa.

Possibilidades:

- novos canais
- API pública
- integrações externas
- marketplace
- automações
- webchat
- Telegram
- Messenger

---

# Funcionalidades Futuras

Estas ideias fazem parte da visão do produto, mas não possuem prioridade neste momento.

Exemplos:

- respostas por áudio
- análise de imagens
- múltiplos modelos de IA
- sugestões inteligentes para empresas
- treinamento assistido
- analytics avançado
- entidade de unidade ou filial, quando o domínio exigir mais do que bases e horários por agente

Essas funcionalidades deverão ser avaliadas futuramente.

---

# Critérios para Evolução

Uma nova funcionalidade somente deverá ser iniciada quando responder positivamente às seguintes perguntas:

1. Resolve um problema real do usuário?

2. Não compromete a simplicidade do produto?

3. Está alinhada com a visão do GuildBox?

4. A fase atual já está suficientemente estável?

Caso alguma resposta seja negativa, a funcionalidade deverá ser reavaliada.

---

# O que NÃO fazer

Durante o desenvolvimento devemos evitar:

- adicionar funcionalidades sem planejamento;
- aumentar a complexidade do MVP;
- antecipar problemas que ainda não existem;
- criar arquitetura para funcionalidades futuras.

---

# Regra Principal

Sempre que surgir uma nova ideia, devemos perguntar:

> Esta funcionalidade pertence à fase atual?

Se a resposta for não, ela deverá ser registrada neste documento e revisitada no momento adequado.

Nosso objetivo não é construir o maior produto possível.

Nosso objetivo é construir o melhor MVP possível.
