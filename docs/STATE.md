# GuildBox — Estado atual

**Atualização:** 2026-12-09
**Backend:** referência histórica da spec 0009: 618 aprovados. Após porte B e R1 da 0010: 348 testes marcados no_db aprovados; integração focal 52/53 (falha histórica de pgvector nativo 0.6.0 vs 0.8.4 exigida pelo teste); Ruff e Alembic check aprovados. Lotes sobrepostos, sem nova suíte completa após R1.
**Frontend:** 79 testes, ESLint e build aprovados na candidata B; frontend não alterado na R1.

Este documento responde apenas “o que existe agora?”. Regras ficam em
[PRODUCT.md](PRODUCT.md); sequência futura em [ROADMAP.md](ROADMAP.md).

## Marco atual

O núcleo técnico, o fluxo Instagram inbound/outbound, o frontend de operação
manual e o primeiro corte de agendamento conversacional estão funcionais. O
produto ainda não é um SaaS de produção autônomo.

**0010 em revisão:** portabilidade de IA e bootstrap nativo offline foram
integrados à branch de desenvolvimento; correções R1 validadas em testes
focais. Execução offline em CPU, RAG e Playground foram demonstrados na
candidata B. A segurança operacional do bootstrap, a qualidade dos modelos
locais, agenda conversacional persistida e homologação pós-R1 permanecem
pendentes na R2. Não houve aceite final. Veja [OFFLINE.md](OFFLINE.md).

## Pronto

### Plataforma

- Company, Owner, Operator e isolamento multi-tenant;
- signup, login, convite e recuperação de senha;
- configuração da empresa e equipe;
- CORS configurável e inventário de ambiente;
- ambiente Docker local e Compose de produção preparado;
- bootstrap nativo offline com dependências pré-provisionadas (em revisão R2).

### Canais e atendimento

- Channel Instagram lógico;
- um Profile Zernio por Company, criado ou recuperado sob demanda;
- conexão, callback, saúde, reconexão e desconexão;
- webhook HMAC, anti-replay e deduplicação;
- inbound real do Instagram;
- outbound manual ou automático conforme ambiente;
- Customer, Conversation, Message e estados de atendimento;
- handoff, assumir, liberar, devolver à IA, fechar e reabrir;
- resposta humana idempotente;
- outbox com retry, lease, autorização, dead-letter e recibos;
- eventos `sent`, `delivered`, `read` e `failed`.

### Funcionários Virtuais e IA

- CRUD, ativação, pausa, agenda e comportamento fora do horário;
- somente um Agent ativo por Channel;
- Owner pode mover Agent entre Channels respeitando a regra de ativo único;
- propostas de alteração de Operator;
- Playground efêmero;
- Agent Runtime interno para orquestrar capabilities antes do LLM;
- provedores Ollama local/remoto e OpenAI-compatible configuráveis por função
  (chat, planner, agenda V2, embeddings); adaptador externo validado por contrato,
  sem homologação com fornecedor externo real;
- prompt em mensagens reais (spec 0005): `system` com plataforma,
  Funcionário e Ficha da Empresa, histórico como turnos e evidência como
  dados do turno; o modelo sempre escreve a resposta (FAQ literal só com o
  provedor indisponível) e o Perfil publicado conta como evidência;
- busca unificada de conhecimento (estruturado + documentos sempre), com
  degradação para lexical quando o embedding falha;
- detecção de vazamento de instrução (`instruction_leak`);
- roteador por inferência como padrão (`AGENT_ROUTER=llm`, specs 0008 e
  0009): planner com saída JSON validada, histórico e estado da conversa,
  executor por rota, guardrail de pedido explícito de humano antes do planner
  e fallback final explícito e seguro quando o planner falha;
- modo `AGENT_ROUTER=tools` (opt-in): o modelo principal planeja e responde
  com ferramentas (busca, catálogo, agenda, humano, oferta de humano), com
  limites, precedência de ações terminais e queda para o `llm` sem suporte a
  ferramentas;
- o roteador determinístico por intenção, os classificadores (regex,
  embeddings, LLM pequeno) e as respostas instantâneas foram removidos (0009);
- fallback seguro e handoff por conhecimento insuficiente;
- telemetria técnica das chamadas de modelo.

### Conhecimento

- Perfil da Empresa (fatos institucionais da Company, para todos os Agents);
- Bases associadas explicitamente a Agents, com uma Base principal por Company;
- políticas visíveis ao cliente, FAQ, produtos e serviços (regras da empresa
  foram convertidas em políticas ou comportamento do Agent);
- comportamento e refinamento por Agent (emojis, identificação, quando chamar
  humano, assuntos proibidos, nunca prometer, complemento e exclusões do
  Perfil);
- onboarding guiado (template v2) com preview/publicação por destino: Perfil,
  políticas, FAQ e catálogo; comportamento fica pendente para o Agent;
- onboarding da Empresa em passos (`/app/conhecimento/onboarding`), com um
  rascunho por Company, revisão pelo backend e publicação na Base principal;
- formulário do Funcionário em três etapas, com as perguntas de comportamento
  do template, sugestões a partir do Perfil, pré-preenchimento pelo onboarding
  publicado e Base principal associada por padrão;
- embeddings semânticos próprios para políticas, FAQ, produtos, serviços e o
  Perfil (Base principal), reindexados automaticamente por worker após cada
  alteração, com recuperação de reindexação órfã;
- status de reindexação por Base e botão manual de reindexação para Owner;
- busca estruturada híbrida: semântica quando indexada, lexical como fallback;
- catálogo como consulta (spec 0006): preço, duração e disponibilidade saem
  da tabela por `catalog_lookup` (trigram `pg_trgm`), nunca de texto
  embedado; bloco "CATÁLOGO CONSULTADO" no turno; fallback tipado em pt-BR;
  endpoint técnico `POST /ai/agents/{id}/catalog-lookup`;
- CSV/XLSX com processamento e preview;
- chunks, embeddings, pgvector e retrieval;
- storage local substituível por S3/R2.

### Frontend

- autenticação e shell responsivo;
- Home operacional com "Primeiros passos" calculados pelo backend
  (`/companies/me/readiness`) e confirmação antes de ativar com a operação
  incompleta;
- empresa, equipe e canais;
- Funcionários Virtuais, aprovações e Playground;
- conhecimento e documentos;
- Inbox e resposta humana;
- operação do outbox;
- conexão e saúde Zernio;
- agenda administrativa.

### Agendamentos S0–S4 inicial

- profissionais, serviços executados e regras semanais;
- bloqueios pontuais;
- motor de slots;
- reserva manual idempotente com snapshots;
- prevenção PostgreSQL de sobreposição;
- cancelamento com motivo e autoria;
- Owner configura; Owner e Operator operam reservas;
- dados demo para `ciro@ciro.com`;
- tela `/app/agendamentos`;
- toggle `appointments_enabled` por Funcionário Virtual, desligado por padrão;
- agenda conversacional pelo especialista V2, único motor desde a 0009
  (a V1 e seu rascunho `AppointmentDraft` saíram do runtime; a tabela fica):
  a rota `scheduling` do planner abre/continua a sessão, com serviço, data,
  período e horário extraídos pelo planner;
- oferta de slots reais, filtro por período, escolha de opção e confirmação
  explícita;
- consulta e cancelamento de reservas confirmadas pela conversa;
- criação transacional com origem `agent`;
- confirmação pelo outbox normal.

## Meta do roteador por inferência (spec 0008)

Meta para trocar o padrão para `llm`: acurácia ≥ 95 % nas 50 frases
convertidas, ≥ 90 % nos casos com estado, p95 ≤ 2,5 s e fallback ≤ 3 %, em 3
execuções consecutivas de `evaluate_router.py` (87 casos de
`evaluations/router_cases.json`).

**Atingida em 2026-10-27** (commit `381b416`, provider de desenvolvimento
Ollama Cloud, `AGENT_ROUTER_MODEL=gpt-oss:120b`, `AGENT_ROUTER_THINK=low`,
timeout 4 s, confiança mínima 0,55, histórico 6; o default `qwen3.5:4b` da
SPEC não existe nesse provedor):

| Execução | Convertidas | Com estado | p95 | Fallback |
|---|---|---|---|---|
| 1 | 96,0 % | 100 % | 1.396 ms | 0,0 % |
| 2 | 96,0 % | 97,2 % | 1.427 ms | 0,0 % |
| 3 | 96,0 % | 100 % | 1.327 ms | 1,15 % |

Relatórios completos em
`docs/planning/specs/0008-roteador-inferencia-f1/avaliacao/`.

Avaliação final da 0009 (2026-10-27, `gpt-oss:120b`, depois das remoções):

| Modo | Convertidas | Com estado | p95 | Fallback |
|---|---|---|---|---|
| `llm` | 100 % | 100 % | 1.434 ms | 0,0 % |
| `tools` (opt-in) | 86 % | 86,1 % | 1.741 ms | 0,0 % |

O modo `tools` fica abaixo do planner e por isso segue opt-in.

## Lacunas atuais

### Próximo corte: agenda S4.2

- validar E2E pelo Instagram/Zernio;
- preview no Playground sem persistir reserva;
- melhorar indicação visual de quais Agents podem agendar;
- reoferta quando o horário ficar indisponível.

### Funcionários Virtuais

- mensagens rápidas configuráveis por Company/Agent.

### MVP operacional

- configuração da automação outbound pela interface;
- paginação de Conversations e Messages;
- drainer periódico e alertas básicos;
- teste E2E completo sem intervenção técnica.

### Produção

- Resend com domínio verificado;
- S3/R2;
- Neon e Upstash implantados;
- backups, métricas e alertas;
- retenção e revisão de segurança;
- acessibilidade e testes E2E.

## Adiado

- WhatsApp e Messenger;
- Stripe, planos, créditos e cobrança;
- relatórios avançados;
- anexos em conversas;
- múltiplas unidades;
- integração GiroBox e calendários;
- marketplace e API pública.

## Decisões ainda abertas para agenda

- antecedência mínima;
- horizonte máximo;
- política de feriados;
- alteração manual para `completed` e `no_show`;
- regra de seleção entre profissionais equivalentes;
- disponibilidade de agenda fora do horário de atendimento do Agent.

## Próxima atualização

Ao concluir S4, registrar aqui apenas o novo estado e a próxima lacuna. Detalhes
do contrato ficam em [features/SCHEDULING.md](features/SCHEDULING.md).

O especialista de agenda V2 é o único motor conversacional e está descrito em
[features/SCHEDULING_AGENT_V2.md](features/SCHEDULING_AGENT_V2.md).
