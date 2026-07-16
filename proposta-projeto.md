# GuildBox - Regras de Negócio (MVP)

## Visão Geral

GuildBox é uma plataforma SaaS que permite que pequenas empresas criem, configurem e gerenciem funcionários virtuais (AI Agents) para atender clientes através de canais como Instagram e WhatsApp.

O foco do produto não é vender "chatbots", mas sim permitir que empresas possuam uma equipe virtual treinada para representar seu negócio.

Todo o sistema foi pensado para ser simples para usuários não técnicos.

---

# Conceitos Principais

Existem quatro entidades centrais.

Empresa
↓
Canais
↓
Funcionários Virtuais
↓
Conhecimento

---

## Empresa (Company)

A Company representa uma empresa cliente.

Ela NÃO possui login.

Ela existe apenas como organização do sistema.

Todo acesso ocorre através de usuários.

Uma empresa pode possuir:

- Owner
- Operadores

A empresa também possui:

- Plano contratado
- Status da assinatura
- Créditos disponíveis
- Configurações gerais

---

## Usuários (Users)

Usuários são responsáveis por acessar o sistema.

Existem dois papéis inicialmente.

### Owner

Possui controle total da empresa.

Pode:

- editar planos
- comprar créditos
- convidar operadores
- aprovar alterações dos agentes
- excluir agentes
- alterar configurações

---

### Operator

Pode:

- ativar/desativar agentes
- alterar agente
- solicitar mudanças

Não pode publicar alterações críticas.

Sempre que editar um agente, gera uma solicitação para aprovação do Owner.

---

# Canais (Channels)

No MVP teremos:

Instagram

WhatsApp

Cada canal pertence exclusivamente a uma empresa.

Cada canal representa uma conta conectada.

Exemplos:

Instagram @barbearia

WhatsApp (85)99999...

No futuro outros canais poderão existir.

Messenger

Telegram

Website

Email

etc.

---

# Funcionários Virtuais (Agents)

O agente representa um funcionário virtual.

Nunca chamaremos de chatbot na interface.

Cada agente possui:

- nome
- descrição
- personalidade
- função
- status

Exemplos.

Recepcionista

Consultor

Financeiro

Agendamento

Pós-venda

---

Cada agente pertence a apenas um canal.

Um canal pode possuir vários agentes cadastrados.

Porém apenas UM agente pode permanecer ativo por vez.

Fluxo.

Instagram

↓

Recepcionista (ativo)

Consultor (desligado)

Financeiro (desligado)

O operador escolhe qual agente ficará responsável pelo atendimento.

---

# Conhecimento

O conhecimento é separado por categoria.

Não misturar.

## 1.

System Prompt

Define:

- personalidade
- postura
- regras
- comportamento

Não faz parte do RAG.

---

## 2.

Base de Conhecimento (RAG)

Documentos utilizados para responder perguntas.

Exemplos.

FAQ

Manuais

Documentação

Políticas

Treinamentos

Todos passam por:

Chunk

↓

Embeddings

↓

pgvector

---

## 3.

Tabelas

Informações estruturadas.

Exemplos.

Produtos

Serviços

Preços

Horários

Procedimentos

Idealmente transformadas em dados estruturados.

Não utilizar RAG quando possível.

---

# Atendimento

Quando o agente recebe uma mensagem.

Fluxo.

Mensagem

↓

Busca contexto

↓

Busca documentos

↓

Busca produtos

↓

Monta Prompt

↓

LLM

↓

Resposta

---

Caso não saiba responder.

Pode:

- informar que não possui essa informação
- solicitar contato humano
- encaminhar para responsável

Nunca inventar respostas.

---

# Horário de Funcionamento

Cada agente possui horários próprios.

Exemplo.

Segunda a Sexta.

08:00 às 18:00.

Fora do horário.

Pode:

- permanecer desligado

ou

enviar mensagem automática.

Não utiliza IA fora do horário caso configurado.

---

# Histórico

Toda conversa será armazenada.

Limite inicial.

6 meses.

Antes da exclusão.

Cliente poderá exportar.

---

# Playground

Todo agente possui uma área de testes.

O usuário conversa diretamente com o agente.

Nenhuma mensagem é enviada ao Instagram.

Objetivos.

Testar personalidade.

Testar respostas.

Validar comportamento.

Apenas quando aprovado o usuário publica as alterações.

---

# Créditos

O cliente NÃO compra tokens.

O cliente compra créditos.

Internamente.

Créditos

↓

Tokens

↓

LLM

Essa conversão será invisível para o usuário.

---

# Modelo Financeiro

Existem duas cobranças.

## Assinatura

Responsável por custear.

- plataforma
- banco
- armazenamento
- painel
- integrações
- infraestrutura
- manutenção

---

## Créditos

Responsáveis pelo uso da IA.

Toda interação consome créditos.

A quantidade consumida depende da complexidade da conversa.

O usuário nunca visualizará tokens.

Apenas saldo estimado.

Exemplo.

Você ainda possui aproximadamente:

1.820 atendimentos.

---

# Planos

Plano define.

Quantidade máxima de:

- canais
- agentes
- documentos
- armazenamento

Não define consumo da IA.

O consumo ocorre através dos créditos.

---

# Armazenamento

Documentos enviados ficam separados por empresa.

Inicialmente.

PDF

DOCX

XLSX

CSV

Cada plano possui limite máximo.

---

# Arquitetura Inicial

Backend

Python

FastAPI

SQLAlchemy

Alembic

PostgreSQL

pgvector

Redis

Celery ou Dramatiq

---

Storage

Cloudflare R2

---

Banco

Neon PostgreSQL

---

Pagamentos

Stripe

---

Autenticação

JWT

Refresh Token

---

# Objetivo do MVP

O MVP precisa permitir.

✓ Cadastro de empresa

✓ Cadastro de usuários

✓ Login

✓ Conectar Instagram

✓ Conectar WhatsApp

✓ Criar funcionários virtuais

✓ Ativar um funcionário por canal

✓ Upload de documentos

✓ Construção de embeddings

✓ Conversa via IA

✓ Playground interno

✓ Controle de créditos

✓ Compra de créditos

✓ Controle de assinatura

Todo o restante poderá ser implementado posteriormente.