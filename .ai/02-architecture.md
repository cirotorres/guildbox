# Architecture

> Este documento descreve a arquitetura oficial do GuildBox.
>
> O objetivo é estabelecer uma base sólida para o desenvolvimento do produto, priorizando simplicidade, organização e escalabilidade.

---

# Filosofia

O GuildBox será desenvolvido seguindo uma arquitetura simples, modular e preparada para crescer.

O objetivo do MVP não é suportar milhões de usuários, mas também não deverá exigir reescritas quando o produto evoluir.

Sempre seguiremos o princípio:

> Começar simples, crescer de forma organizada.

Não implementaremos soluções complexas antes que exista necessidade real.

---

# Arquitetura Geral

Frontend

↓

Backend (API)

↓

Workers

↓

Banco de Dados

↓

Serviços Externos

---

# Frontend

Tecnologia

- React
- Vite
- TypeScript

Responsabilidades

- Interface do usuário
- Dashboard
- Configuração dos Funcionários Virtuais
- Gerenciamento de empresas
- Histórico
- Configurações
- Autenticação

O Frontend nunca deverá conter regras de negócio.

Toda regra deverá permanecer no Backend.

---

# Backend

Tecnologia

- Python
- FastAPI

Responsabilidades

- API REST
- Autenticação
- Regras de negócio
- Gerenciamento dos agentes
- Gerenciamento dos canais
- Integrações
- Controle de permissões
- Orquestração da IA

O Backend representa o núcleo do sistema.

---

# Organização

O Backend será um Monólito Modular.

Estrutura inicial:

app/

- api/
- auth/
- companies/
- channels/
- agents/
- conversations/
- ai/
- workers/
- billing/
- shared/

Cada módulo deverá possuir responsabilidade única.

Evitar dependências desnecessárias entre módulos.

---

# Banco de Dados

Tecnologia

- PostgreSQL

Motivos

- Confiabilidade
- Excelente desempenho
- Compatível com pgvector
- JSONB quando necessário
- Facilidade para crescimento

Todo dado pertence a uma Empresa.

O sistema será Multi-Tenant desde o primeiro dia.

---

# Cache e Filas

Tecnologia

- Redis

Responsabilidades

- Cache
- Filas
- Controle de processamento assíncrono

Redis não será utilizado como banco principal.

---

# Workers

Tecnologia

- Dramatiq

Responsabilidades

- Processamento de IA
- Processamento de documentos
- Embeddings
- OCR
- Envio de mensagens
- Processamentos demorados

A API nunca deverá executar tarefas pesadas diretamente.

Sempre que possível, essas tarefas serão delegadas aos Workers.

---

# Inteligência Artificial

Toda comunicação com modelos de IA deverá passar pelo módulo AI.

Nenhuma outra parte do sistema deverá conversar diretamente com OpenAI ou qualquer outro provedor.

Essa decisão permitirá trocar modelos futuramente sem alterar o restante do sistema.

O provedor e o modelo serão escolhidos por configuração interna. Durante a validação
do MVP poderão ser utilizados modelos gratuitos, planos gratuitos de provedores ou
modelos locais, sem criar dependência arquitetural da gratuidade ou de um fornecedor.

As instruções do modelo serão montadas pelo módulo AI. A administração controla as
políticas globais e de segurança; o cliente configura persona e comportamento por uma
interface guiada. O prompt final nunca será editável pelo cliente.

---

# Canais

Instagram e WhatsApp representam apenas canais.

A arquitetura nunca deverá depender diretamente de uma plataforma específica.

Sempre que possível, a comunicação será abstraída através do módulo Channels.

Isso facilitará futuras integrações.

---

# Armazenamento

Documentos enviados pelos clientes não deverão ser armazenados diretamente no banco de dados.

Arquivos serão armazenados em um serviço de objetos compatível com S3.

O banco armazenará apenas suas referências e metadados.

Cloudflare R2 é a opção planejada para produção por implementar uma API compatível
com S3. O desenvolvimento local continuará utilizando MinIO.

---

# Infraestrutura Gerenciada

Neon é a opção planejada para PostgreSQL gerenciado em produção. A aplicação
continuará dependente apenas de PostgreSQL e pgvector, sem utilizar APIs proprietárias
do fornecedor.

---

# Pagamentos

Stripe é a opção planejada para pagamentos quando a camada de cobrança for
implementada. Pagamentos, assinaturas, saldo e custeio do consumo de IA permanecem
fora do MVP de validação.

---

# Docker

Todo ambiente deverá funcionar utilizando Docker Compose.

Objetivos

- Ambiente padronizado
- Facilidade de instalação
- Reprodutibilidade
- Deploy simplificado

---

# n8n

O n8n não faz parte da arquitetura principal.

Caso seja utilizado futuramente, será exclusivamente para automações administrativas e integrações secundárias.

Exemplos

- envio de e-mails
- notificações
- integrações externas
- automações internas

O fluxo principal do atendimento nunca dependerá do n8n.

---

# Escalabilidade

A arquitetura deverá permitir crescimento sem exigir reestruturações completas.

Entretanto, nenhuma solução será implementada antes de existir necessidade real.

Evitaremos complexidade prematura.

---

# Princípios

Toda decisão arquitetural deverá seguir os seguintes princípios:

- simplicidade;
- modularidade;
- baixo acoplamento;
- alta coesão;
- facilidade de manutenção;
- escalabilidade gradual;
- legibilidade do código.

---

# Regra Principal

Sempre que surgir uma dúvida arquitetural, a prioridade será responder:

> Esta decisão torna o sistema mais simples sem impedir sua evolução futura?

Se a resposta for sim, provavelmente estamos seguindo o caminho correto.
