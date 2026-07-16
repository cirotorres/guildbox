# Business Rules

> Este documento define as regras de negócio oficiais da plataforma.
>
> Toda implementação do sistema deverá respeitar estas regras.
>
> Caso alguma funcionalidade entre em conflito com este documento, a funcionalidade deverá ser reavaliada antes de ser implementada.

---

# Objetivo

As regras de negócio representam o comportamento esperado do produto.

Estas regras são independentes da tecnologia utilizada.

Elas deverão permanecer válidas mesmo que a implementação seja alterada futuramente.

---

# Empresas

## BR-001

Toda conta pertence exatamente a uma Empresa.

---

## BR-002

Cada Empresa possui exatamente um Proprietário (Owner).

Não existe suporte para múltiplos proprietários.

Esta decisão simplifica permissões, auditoria e faturamento.

---

## BR-003

Uma Empresa poderá possuir Operadores.

Operadores representam colaboradores autorizados pelo proprietário.

---

## BR-004

Operadores nunca poderão assumir a propriedade da empresa.

---

# Usuários

## BR-005

O Proprietário possui acesso irrestrito ao sistema.

Pode:

- editar agentes;
- excluir agentes;
- conectar canais;
- alterar plano;
- gerenciar usuários;
- aprovar alterações;
- excluir dados.

---

## BR-006

Operadores possuem permissões limitadas.

Inicialmente poderão:

- visualizar agentes;
- ativar agentes;
- pausar agentes;
- solicitar alterações.

---

## BR-007

Operadores não poderão modificar permanentemente um agente.

Toda alteração deverá gerar uma Solicitação de Alteração.

---

## BR-008

Toda Solicitação de Alteração deverá ser aprovada pelo Proprietário antes de entrar em produção.

---

# Canais

## BR-009

A plataforma será orientada por canais.

Instagram e WhatsApp representam apenas implementações específicas de um conceito chamado Channel.

---

## BR-010

Todo Channel pertence exatamente a uma Empresa.

---

## BR-011

Cada Channel representa uma única conta externa.

Exemplos:

- um Instagram Business;
- um número de WhatsApp Business.

---

## BR-012

O sistema deverá permitir novos tipos de canais futuramente sem alterar as regras existentes.

---

# Planos

## BR-013

O plano Basic permite:

- 1 Instagram;
- 1 WhatsApp;
- 1 Funcionário Virtual por canal.

---

## BR-014

O plano Pro permite:

- até 3 Instagrams;
- até 3 WhatsApps;
- até 3 Funcionários Virtuais por canal.

---

## BR-015

Os limites dos planos deverão ser centralizados e nunca espalhados pelo código.

---

# Funcionários Virtuais

## BR-016

Internamente o sistema utiliza o conceito de Agent.

Comercialmente o produto utilizará o termo Funcionário Virtual.

---

## BR-017

Todo Funcionário Virtual pertence exatamente a um Channel.

---

## BR-018

Um Channel poderá possuir vários Funcionários Virtuais cadastrados.

---

## BR-019

Apenas um Funcionário Virtual poderá permanecer ativo por Channel durante o MVP.

Os demais permanecerão pausados.

---

## BR-020

O Funcionário Virtual poderá ser:

- ativado;
- pausado;
- editado;
- removido.

---

## BR-021

Todo Funcionário Virtual possuirá:

- nome;
- personalidade;
- objetivo;
- tom de comunicação;
- regras de comportamento;
- fontes de conhecimento.

---

## BR-022

O usuário nunca editará diretamente prompts.

Toda configuração ocorrerá através da interface.

---

# Personalidade

## BR-023

A identidade do Funcionário Virtual será definida por uma Persona.

A Persona representa:

- comportamento;
- linguagem;
- formalidade;
- uso de emojis;
- estilo de escrita.

---

## BR-024

Conhecimento e personalidade representam conceitos distintos.

---

# Conhecimento

## BR-025

A plataforma deverá separar os tipos de conhecimento.

Os principais grupos são:

- Documentos;
- Perguntas Frequentes;
- Produtos e Serviços;
- Regras da Empresa.

---

## BR-026

Cada grupo de conhecimento deverá possuir estratégia própria de processamento.

---

## BR-027

Produtos deverão ser tratados como dados estruturados sempre que possível.

---

## BR-028

Documentos poderão ser convertidos internamente em estruturas otimizadas para consulta.

---

## BR-029

Regras da Empresa não deverão utilizar busca vetorial quando puderem ser aplicadas diretamente como instruções do agente.

---

# Atendimento

## BR-030

Cada Funcionário Virtual possuirá sua própria configuração de horário de
atendimento e fuso horário.

---

## BR-031

O Funcionário Virtual deverá respeitar sua configuração de disponibilidade.

---

## BR-032

Fora do horário de atendimento o sistema poderá:

- pausar automaticamente;
- ignorar mensagens;
- responder utilizando mensagem automática.

O comportamento será configurável.

---

## BR-033

Quando não souber responder, o Funcionário Virtual deverá seguir a estratégia definida pela Empresa.

Exemplos:

- encaminhar para humano;
- informar telefone;
- informar WhatsApp;
- solicitar novo contato.

---

# Histórico

## BR-034

Toda conversa deverá ser registrada.

---

## BR-035

O histórico permanecerá armazenado por até 6 meses.

---

## BR-036

Antes da remoção definitiva deverá existir possibilidade de exportação.

---

## BR-037

A memória conversacional poderá ser reiniciada por decisão administrativa.

---

# Inteligência Artificial

## BR-038

O modelo de IA utilizado será definido exclusivamente pela plataforma.

O cliente não escolherá modelos.

---

## BR-039

A plataforma deverá permitir substituição do modelo de IA sem impacto na experiência do usuário.

---

# Simulação de Atendimento

## BR-040

Todo Funcionário Virtual poderá ser testado em uma Simulação de Atendimento antes
de ser ativado em um canal.

---

## BR-041

A simulação deverá utilizar a mesma configuração salva de personalidade,
comportamento, regras e conhecimento utilizada no atendimento real.

---

## BR-042

Mensagens da simulação nunca serão enviadas ao canal externo e não poderão ser
confundidas com conversas reais de clientes.

---

## BR-043

A simulação não exigirá que o Funcionário Virtual ou seu Channel estejam ativos.

---

## BR-044

Somente usuários da Empresa poderão simular seus Funcionários Virtuais. O isolamento
Multi-Tenant permanece obrigatório durante todo o fluxo.

---

# Bases de Conhecimento

## BR-045

Toda Base de Conhecimento pertence exatamente a uma Empresa.

---

## BR-046

Um Funcionário Virtual poderá utilizar uma ou mais Bases de Conhecimento da sua
Empresa. Uma mesma Base de Conhecimento poderá ser compartilhada por vários
Funcionários Virtuais.

---

## BR-047

Durante um atendimento, o AI Engine consultará somente as Bases de Conhecimento
associadas ao Funcionário Virtual responsável.

A associação define seleção de contexto. Controle de acesso de usuários a conteúdo
confidencial dentro da mesma Empresa não faz parte do MVP.

---

## BR-048

O MVP não possuirá uma entidade de filial ou unidade. Bases distintas poderão
representar informações específicas de locais diferentes até que unidade se torne
um conceito de negócio necessário.

---

# Construção das Instruções

## BR-049

As instruções enviadas ao modelo serão construídas pela plataforma a partir de:

- políticas globais e de segurança definidas pela administração;
- persona e comportamento configurados pelo usuário através da interface;
- regras e bases de conhecimento associadas ao Funcionário Virtual;
- contexto relevante do atendimento.

O usuário nunca visualizará nem editará diretamente as instruções finais.

---

# Alterações e Simulação

## BR-050

Para o Proprietário, a Simulação de Atendimento será opcional antes da ativação
ou publicação de uma configuração.

---

## BR-051

O Operador poderá simular uma proposta de alteração, mas essa proposta somente
entrará em produção após aprovação do Proprietário.

A simulação nunca concederá ao Operador permissão para modificar diretamente a
configuração publicada.

---

# Cobrança

## BR-052

A cobrança futura separará:

- acesso à plataforma e limites do plano;
- consumo dos modelos de Inteligência Artificial pelos Funcionários Virtuais.

Essa camada não faz parte do MVP de validação.

---

# Evolução

## BR-053

Funcionalidades futuras deverão preservar compatibilidade com estas regras.

Mudanças estruturais deverão gerar uma nova versão deste documento.
