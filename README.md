# GuildBox

Plataforma SaaS multiempresa para pequenas empresas criarem e operarem
Funcionários Virtuais em canais de atendimento. O primeiro canal validado é o
Instagram via Zernio.

## Documentação

Comece sempre por este mapa:

| Documento | Quando consultar |
|---|---|
| [Produto](docs/PRODUCT.md) | visão, escopo, papéis e regras de negócio |
| [Arquitetura](docs/ARCHITECTURE.md) | módulos, dados, IA e decisões técnicas |
| [Estado atual](docs/STATE.md) | o que está pronto, lacunas e próximo passo |
| [Roadmap](docs/ROADMAP.md) | sequência de evolução do produto |
| [API](docs/API.md) | endpoints e ligação frontend ↔ backend |
| [Planejamento](docs/planning/README.md) | processo de specs, plano de execução em TDD e [quadro](docs/planning/QUADRO.md) da spec ativa |
| [Mapa do backend](docs/backend/MAPA.md) | onde cada rota, tabela, variável, worker e teste vive em `backend/` |
| [Backend técnico](docs/backend/TECNICO.md) | como o backend funciona por dentro, flags, estado da suíte e dívidas |
| [Desenvolvimento](docs/DEVELOPMENT.md) | Docker, portas, comandos e testes |
| [Fluxo de conversa](docs/features/CONVERSATION_FLOW.md) | intenção, ordem de parada e busca de conhecimento |
| [Conhecimento](docs/features/KNOWLEDGE.md) | catálogo, documentos e indexação |
| [Onboarding e RAG](docs/features/KNOWLEDGE_ONBOARDING_AND_RAG.md) | onboarding guiado e índice semântico estruturado |
| [Agendamentos](docs/features/SCHEDULING.md) | contrato da agenda e pipeline do Agent |
| [Agenda V2](docs/features/SCHEDULING_AGENT_V2.md) | especialista interno de agenda, ligado por flag |
| [Zernio](docs/integrations/ZERNIO.md) | canais, Profiles, webhooks e entrega |
| [E-mail](docs/integrations/EMAIL.md) | Resend e proteções de e-mail |
| [Histórico](docs/HISTORY.md) | marcos concluídos, sem servir como regra vigente |

## Ordem de autoridade

Quando houver divergência:

1. código, migrations, testes e OpenAPI;
2. [regras do produto](docs/PRODUCT.md);
3. [estado atual](docs/STATE.md);
4. documento específico da funcionalidade ou integração;
5. roadmap;
6. histórico.

Documentação externa de fornecedores não é regra do GuildBox. Contratos
externos devem ser confirmados na documentação oficial antes de uma alteração.

## Regra de manutenção

Cada ciclo de implementação atualiza somente:

1. `docs/STATE.md`, se o estado ou próximo passo mudou;
2. o documento da funcionalidade afetada;
3. `docs/API.md`, se o contrato HTTP mudou;
4. `docs/ROADMAP.md`, quando um marco for concluído;
5. `docs/backend/MAPA.md`, se a estrutura do backend mudou (módulo, rota,
   tabela, variável, worker ou script);
6. uma entrada curta em `docs/HISTORY.md`.

Não criar notas de sessão, roadmaps paralelos ou um novo planejamento quando já
existir um documento canônico para o assunto. Specs e planos de execução vivem
somente em `docs/planning/`; o roadmap continua dono da sequência dos marcos.

