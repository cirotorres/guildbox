# Database

> Este documento define a estrutura inicial do banco de dados do GuildBox.
>
> O objetivo é representar o domínio do sistema de forma simples, organizada e preparada para evolução.
>
> O banco deverá atender completamente o MVP, evitando complexidade desnecessária.

---

# Princípios

O banco de dados deverá seguir os seguintes princípios:

- simplicidade;
- baixo acoplamento;
- responsabilidade única;
- suporte a Multi-Tenant;
- fácil evolução.

O objetivo não é prever todas as funcionalidades futuras.

Novas entidades serão criadas apenas quando houver necessidade real.

---

# Chaves Primárias

Todas as entidades utilizarão UUID como chave primária.

Motivos:

- maior segurança em APIs;
- facilidade de integração futura;
- consistência entre serviços;
- melhor suporte para crescimento da plataforma.

---

# Multi-Tenant

Toda informação pertence a exatamente uma Empresa.

Nenhuma empresa poderá acessar dados de outra.

Sempre que necessário, as entidades deverão possuir relacionamento direto ou indireto com Company.

---

# Entidades

## Company

Representa a empresa que utiliza o GuildBox.

Responsabilidades:

- informações da empresa;
- plano contratado;
- configurações gerais.

Relacionamentos:

Company

├── Users

├── Channels

├── KnowledgeBases

└── Customers

---

## User

Representa uma pessoa que acessa o sistema.

Papéis iniciais:

- Owner
- Operator

Responsabilidades:

- autenticação;
- permissões;
- ações administrativas.

Todo usuário pertence a uma única empresa.

---

## Channel

Representa um canal oficial de atendimento.

Exemplos:

- Instagram
- WhatsApp

A arquitetura nunca dependerá diretamente de um tipo específico de canal.

Cada Channel pertence a uma única empresa.

Um Channel poderá possuir vários Funcionários Virtuais cadastrados.

---

## Agent

Representa um Funcionário Virtual.

Responsabilidades:

- personalidade;
- comportamento;
- regras;
- configurações;
- horário e fuso de atendimento;
- comportamento fora do horário.

Cada Agent pertence exatamente a um Channel.

Durante o MVP apenas um Agent poderá permanecer ativo por Channel.

Um Agent poderá utilizar uma ou mais KnowledgeBases da sua Company.

---

## Customer

Representa um cliente da empresa.

Não representa um usuário do GuildBox.

Responsabilidades:

- identificação;
- histórico;
- memória futura.

Cada Customer pertence a uma única empresa.

---

## Conversation

Representa um atendimento iniciado entre um cliente e um Funcionário Virtual.

Responsabilidades:

- organizar mensagens;
- registrar contexto do atendimento.

Cada Conversation pertence a:

- Customer
- Channel
- Agent

---

## Message

Representa cada mensagem trocada durante uma conversa.

Uma Conversation possui várias Messages.

Responsabilidades:

- registrar perguntas;
- registrar respostas;
- permitir auditoria;
- reconstruir histórico.

---

## KnowledgeBase

Representa uma coleção de conhecimentos da Empresa que pode ser compartilhada por
um ou mais Funcionários Virtuais.

Exemplos:

- Geral;
- Unidade Centro;
- Unidade Shopping;
- Catálogo de Serviços.

Cada KnowledgeBase pertence exatamente a uma Company.

Agents e KnowledgeBases possuem relacionamento muitos-para-muitos. A tabela de
associação é um detalhe técnico e não representa uma nova entidade de negócio.

---

## Knowledge

Representa uma fonte de conhecimento utilizada pelo Funcionário Virtual.

Exemplos:

- documentos;
- FAQ;
- produtos;
- regras da empresa.

Cada Knowledge pertence exatamente a uma KnowledgeBase e, por meio dela, a uma
Company.

Cada tipo poderá possuir estratégia própria de processamento.

---

## Document

Representa um arquivo enviado pela empresa.

Responsabilidades:

- armazenar referência do arquivo;
- controlar processamento;
- servir como origem para geração de conhecimento.

Os arquivos não serão armazenados diretamente no banco.

Apenas seus metadados.

---

# Relacionamentos

Company

├── Users

├── Channels

│      └── Agents

│

├── Customers

│      └── Conversations

│                └── Messages

│

└── KnowledgeBases

        └── Knowledge

                └── Documents

Agents ↔ KnowledgeBases

---

# Configurações

Sempre que possível, configurações específicas deverão permanecer próximas da entidade responsável.

Exemplo:

Configurações de comportamento pertencem ao Agent.

Configurações de horário e comportamento fora do horário pertencem ao Agent.

Conhecimentos pertencem a KnowledgeBases da Company e são disponibilizados aos
Agents por associação explícita.

Configurações da empresa pertencem à Company.

Evitar tabelas genéricas de configuração durante o MVP.

---

# Evolução

O modelo foi desenhado para permitir crescimento gradual.

Alguns conceitos poderão ser separados futuramente, como:

- unidades ou filiais, quando possuírem regras próprias além do conhecimento;
- Personas reutilizáveis;
- múltiplos modelos de IA;
- memória persistente;
- analytics;
- workflows.

Essas funcionalidades não fazem parte da estrutura inicial.

Serão adicionadas apenas quando agregarem valor ao produto.

---

# Regra Principal

Sempre que surgir uma nova entidade, deverá ser feita a seguinte pergunta:

> Esta entidade representa um novo conceito do negócio ou apenas um detalhe de implementação?

Se representar apenas um detalhe técnico, ela não deverá existir como tabela independente.

A simplicidade do domínio sempre terá prioridade.
