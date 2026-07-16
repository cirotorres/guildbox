# Product Vision

> "Construindo funcionários digitais inteligentes para pequenas empresas."

---

# Visão

Este projeto tem como objetivo criar uma plataforma SaaS capaz de permitir que qualquer empresa possua seu próprio atendente virtual baseado em Inteligência Artificial.

O produto não pretende ser apenas um chatbot.

O objetivo é construir um funcionário digital capaz de representar a empresa em diferentes canais de comunicação, compreender seu contexto, aprender sobre seu negócio e oferecer um atendimento natural, consistente e personalizado.

Toda a complexidade relacionada à Inteligência Artificial deverá permanecer invisível para o usuário final.

O cliente nunca deverá precisar conhecer conceitos como prompts, embeddings, modelos de linguagem, RAG ou memória conversacional.

A plataforma será responsável por transformar configurações simples em agentes inteligentes altamente especializados.

---

# Problema

Milhares de pequenas empresas utilizam Instagram e WhatsApp como principal canal de atendimento.

Essas empresas normalmente enfrentam problemas como:

- demora nas respostas;
- perda de vendas por falta de atendimento;
- repetição constante das mesmas perguntas;
- dependência do proprietário para responder mensagens;
- dificuldade em manter um atendimento padronizado.

Além disso, a maioria das soluções de IA disponíveis exige conhecimento técnico ou configurações complexas.

Nosso objetivo é eliminar essa barreira.

---

# Missão

Permitir que qualquer pequeno empresário tenha acesso a um funcionário virtual inteligente sem precisar aprender Inteligência Artificial.

---

# Público-alvo

Inicialmente:

- Barbearias
- Salões de beleza
- Clínicas
- Restaurantes
- Academias
- Pequenos comércios
- Prestadores de serviços

Posteriormente:

Qualquer empresa que realize atendimento digital.

---

# Filosofia do Produto

A simplicidade sempre será prioridade.

Toda decisão deverá responder à seguinte pergunta:

> "Isso torna o produto mais simples para quem paga?"

Se a resposta for não, a funcionalidade deverá ser reavaliada.

---

# O que o usuário NÃO verá

O usuário nunca deverá interagir diretamente com:

- Prompts
- Modelos de IA
- Embeddings
- Chunking
- Context Window
- Temperatura
- Tokens
- Vetores
- RAG
- Memória Conversacional

Esses conceitos pertencem exclusivamente ao funcionamento interno da plataforma.

---

# O que o usuário verá

A plataforma deverá apresentar apenas conceitos familiares ao empresário.

Exemplos:

- Nome do atendente
- Foto
- Personalidade
- Tom de voz
- Horário de atendimento
- Produtos
- Serviços
- Perguntas frequentes
- Regras da empresa
- Documentos
- Site
- Catálogo

Toda configuração deverá acontecer através de uma interface guiada.

---

# Princípios Fundamentais

## Simplicidade

O usuário nunca deverá sentir que está configurando uma Inteligência Artificial.

Ele deverá sentir que está treinando um novo funcionário.

---

## Modularidade

Cada parte do sistema deverá possuir uma responsabilidade única.

Novos canais poderão ser adicionados sem alterar o funcionamento dos agentes.

---

## Escalabilidade

Toda arquitetura deverá ser construída pensando em milhares de empresas utilizando a plataforma simultaneamente.

---

## Multi-tenant

Toda informação pertence a uma empresa.

Nenhuma empresa poderá acessar informações de outra.

O isolamento dos dados é um requisito obrigatório.

---

## Evolução Contínua

O produto deverá evoluir sem exigir grandes reestruturações arquiteturais.

As decisões tomadas hoje deverão facilitar futuras expansões.

---

# Unidade Principal do Produto

A principal entidade do sistema será a Empresa.

Cada empresa poderá possuir múltiplos canais de atendimento.

Exemplo:

Empresa

↓

Instagram

↓

WhatsApp

↓

Outros canais futuramente

Cada canal possuirá seus próprios agentes.

Cada agente pertence exatamente a um canal.

---

# Canais

A plataforma deverá ser independente de plataforma.

Instagram e WhatsApp são apenas canais.

No futuro poderão existir:

- Webchat
- Telegram
- Messenger
- API pública
- Outros canais

A Inteligência Artificial nunca deverá depender diretamente de um canal específico.

---

# Agentes

Cada canal poderá possuir múltiplos agentes cadastrados.

Entretanto, para manter o MVP simples, o usuário será responsável por definir qual agente estará ativo.

Essa decisão reduz complexidade operacional e evita roteamentos inteligentes prematuros.

No futuro poderão existir mecanismos automáticos de seleção de agentes.

---

# Papel do Agente

O agente representa um funcionário digital.

Seu objetivo é:

- responder clientes;
- conhecer os produtos da empresa;
- conhecer seus documentos;
- respeitar as regras definidas pelo proprietário;
- manter um comportamento consistente;
- utilizar memória quando apropriado;
- responder utilizando a base de conhecimento disponível.

Uma Empresa poderá organizar seu conhecimento em bases distintas e associar a
cada Funcionário Virtual apenas as bases necessárias para sua função.

Isso permitirá, por exemplo, compartilhar informações gerais da marca e manter
separadas as informações de unidades com endereços, eventos ou serviços diferentes,
sem exigir um conceito de filial durante o MVP.

---

# Controle Humano

O proprietário sempre terá controle total sobre seus agentes.

Será possível:

- ativar;
- desativar;
- editar;
- substituir;
- remover.

Nenhuma decisão crítica deverá impedir intervenção humana.

---

# Quando a IA não souber responder

A plataforma deverá permitir estratégias configuráveis.

Exemplos:

- transferir para atendimento humano;
- informar um telefone;
- informar um WhatsApp;
- solicitar que o cliente aguarde;
- fornecer outro canal de contato.

O comportamento deverá ser definido pela empresa.

---

# Objetivo do MVP

O MVP deverá permitir que uma empresa:

- crie uma conta;
- conecte seu Instagram;
- crie agentes;
- envie documentos;
- configure comportamento;
- organize e associe bases de conhecimento aos agentes;
- configure o horário de cada agente;
- simule o atendimento antes da ativação;
- responda automaticamente mensagens recebidas.

Nenhuma funcionalidade deverá atrasar este objetivo.

---

# Evolução Planejada

Após validação do MVP, poderão ser adicionados:

- WhatsApp;
- cobrança da plataforma e do consumo de IA;
- memória avançada;
- múltiplos modelos de IA;
- integração com agenda;
- integração com ERP;
- integração com CRM;
- respostas a comentários;
- automações;
- analytics;
- integrações externas.

---

# Integração com GiroBox

Este produto deverá ser preparado desde sua concepção para futura integração com o GiroBox.

No futuro, os agentes poderão consultar informações diretamente no sistema de gestão, como:

- preços;
- estoque;
- agenda;
- clientes;
- pedidos;
- vendas;
- caixa.

Essa integração transformará o agente em um verdadeiro funcionário digital capaz de responder utilizando dados reais da empresa.

---

# O que este produto NÃO pretende ser

Este projeto não pretende ser:

- um construtor de prompts;
- um chatbot genérico;
- um fluxo de automação visual;
- um sistema de marketing;
- uma ferramenta de disparo em massa.

O foco será sempre atendimento inteligente e assistentes digitais personalizados para empresas.

---

# Nossa definição de sucesso

O sucesso deste produto não será medido pela quantidade de funcionalidades.

Será medido pela capacidade de permitir que um pequeno empresário configure um atendente virtual em poucos minutos, sem precisar conhecer Inteligência Artificial, e que esse atendente seja capaz de representar sua empresa de forma natural, confiável e eficiente.
