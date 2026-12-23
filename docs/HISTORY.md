# GuildBox — Histórico resumido

Este arquivo registra marcos, não instruções. Estado vigente:
[STATE.md](STATE.md).

## 2026-12-09 — 0010: porte B e revisão R1 (em andamento)

- porte fiel da candidata de portabilidade de provedores e bootstrap nativo;
- correções R1 de isolamento de credenciais, configuração independente,
  identidade vetorial e reindexação transacional; regressão focal validada;
- execução offline demonstrada na candidata B; segurança operacional e
  homologação pós-R1 pendentes, sem aceite final da spec.
- guia de execução: [OFFLINE.md](OFFLINE.md).

## 2026-10-27 — R2: estabilização pós-revisão independente (0002–0009)

- suíte não depende mais de `AGENT_ROUTER_*` do `.env` (fixados no default da
  classe pelo `conftest`);
- modo `tools`: texto livre do modelo só com evidência de ferramenta; resposta
  direta pelo contrato `[DIRETA:<tipo>]` com texto fixo; fato sem evidência
  vira oferta de humano (`tools_no_evidence`);
- `query_from_message` removida: rota `catalog` só pelo payload do planner;
- `AGENT_ROUTER_TIMEOUT_SECONDS` vira prazo total do planner;
- detalhes: handoff do Ciclo 2, seção R2.

## 2026-10-27 — Roteador por inferência, fase 2: tools e limpeza (spec 0009)

- `AGENT_ROUTER=llm` passa a ser o padrão; `tools` (opt-in) deixa o modelo
  principal planejar com `search_knowledge`, `lookup_catalog`,
  `open_scheduling`, `request_human` e `reply_human_offer`, com limites de
  chamadas, rodadas, itens e caracteres, cache por turno e uma única ação
  terminal por turno (emenda E6); sem suporte a tools cai no `llm`;
- falha do planner tem fallback final explícito e seguro (emenda E5), sem
  modelo principal nem agenda, testado para timeout, erro HTTP, JSON e schema;
- removidos: roteador determinístico, classificadores de intenção (regex,
  embeddings, LLM pequeno), respostas instantâneas, agenda V1 (10 módulos,
  extractor e `SCHEDULING_ENGINE_VERSION`), detectores da V2, heurísticas de
  retrieval, leitura regex da oferta de humano, `provider.complete`, avaliação
  de intenções e a tabela `knowledge_onboarding_templates` (migration
  `e1f2a3b4c5d6`); `appointment_drafts` permanece;
- **linhas em `backend/app` na 0009: −3.556 / +750 (líquido −2.806)**; só os
  blocos de remoção: −3.498 / +88; arquivos apagados somavam 2.644 linhas;
- autocorreções: período "amanhã" lido como "manhã" na V2; descrições das
  ferramentas sem valores aceitos (modo tools 54 % → 85 %);
- avaliação final: `llm` 100 %/100 %, p95 1,43 s, fallback 0 %; `tools` 86 %,
  p95 1,74 s (opt-in);
- validação: números no PLANO da 0009 e no handoff do Ciclo 2.

## 2026-10-27 — Roteador por inferência, fase 1 (spec 0008)

- `agent_runtime/planner.py`: `PlannerDecision` validado (schema sem `$ref`
  como `format`), `plan_turn` com fallback auditável (`timeout`,
  `provider_error`, `invalid_json`, `schema_violation`) e corte por confiança
  para `clarify`; prompt versionado em `planner_prompt.txt`;
- runtime com `AGENT_ROUTER=llm`: guardrails pré, planner com histórico,
  oferta de humano, sessão de agenda e catálogo, executor por rota; V2 consome
  `scheduling_signal`; engine aceita `retrieval_query`/`catalog_query`;
  pipeline delega a oferta de humano ao planner; Playground pelo planner;
- `replies.py` centraliza as respostas fixas; telemetria `origin=router`;
- `router_cases.json` (50 convertidas + 37 escritas à mão, 36 com estado), `evaluate_router.py`
  e `make local-eval-router`;
- avaliação real revelou que o default `qwen3.5:4b` não existe no Ollama Cloud
  de dev e que o prompt não explicitava o aninhamento do JSON; corrigido sem
  alterar casos nem metas. Meta atingida em 3 execuções consecutivas
  (detalhe em `STATE.md`); `deterministic` continua padrão e fallback;
- validação: 689 testes no backend, 79 no frontend.

## 2026-10-27 — Catálogo como consulta estruturada (spec 0006)

- `pg_trgm` e índices GIN em `knowledge.name` e `catalog_items.category`
  (migration `d7e8f9a0b1c2`);
- `knowledge/catalog_lookup.py`: `lookup` tipado (trigram + ILIKE + embedding
  complementar, corte mínimo, filtros e sorts por preço) e `query_from_message`
  determinístico (transitório até a 0008);
- índice semântico e excerpt lexical de produto/serviço sem preço,
  disponibilidade, duração, SKU e unidade; `format_price` único;
- bloco "CATÁLOGO CONSULTADO" no prompt, sem duplicar a evidência; fallback
  sem provedor pelos itens tipados; agenda V2 lê o catálogo pelo `lookup`;
- endpoint técnico `POST /ai/agents/{id}/catalog-lookup`;
- validação: suíte backend verde (números no PLANO da 0006).

## 2026-10-27 — Prompt e contexto: Ficha da Empresa e resposta natural (spec 0005)

- provider baseado em mensagens (`AIProvider.chat(messages, response_format)`);
  `complete()` fica como wrapper até a 0009;
- `build_agent_messages`: `system` com plataforma, Funcionário e Ficha da
  Empresa; histórico como turnos `user`/`assistant`; evidência no último
  `user`; orçamentos 35/25/40 com avisos `context_truncated:<bloco>`;
- `search_knowledge` único: políticas viram evidência, documentos sempre
  buscados, desempate por tipo, `retrieval_degraded` na falha do embedding;
  saem os três ajustes institucionais;
- o modelo sempre escreve; FAQ literal só com provedor indisponível
  (`faq_direct_fallback`); Perfil publicado conta como evidência
  institucional; `leak_check` (`instruction_leak`);
- `ai_usage_records.prompt_characters` e `evidence_count` (migration
  `c5d1e2f3a4b5`); Playground traduz os avisos novos;
- validação: suíte backend e frontend verdes (números no PLANO da 0005).

## 2026-10-27 — Pipeline do novato e reindexação automática (spec 0007)

- `GET /companies/me/readiness`: checklist de prontidão (canal, Perfil,
  ofertas, Funcionário, Playground, ativo, conhecimento) com score e nível;
- reindexação automática do conhecimento estruturado por job (um envio por
  requisição, debounce por versão, erro gravado) e recuperação de órfãos
  disparada no boot do worker, no fim de cada job e na leitura de Bases e da
  prontidão (emenda E4); migration `ba8b08f2edcc`;
- `POST /knowledge/bases/primary`; `POST .../structured-index` responde 202
  com a reindexação automática;
- frontend: "Primeiros passos" na Home (sem rótulos F3/F4/F5), confirmação
  antes de ativar, criação da Base principal pelo Agent, indicador
  "Atualizando conhecimento…" e cartão do Perfil em Conhecimento.

## 2026-10-27 — Onboarding dividido: Empresa e Funcionário (spec 0004)

- runs de onboarding no escopo da Company (`/knowledge/onboarding-runs*`),
  um rascunho por Company, revisões pelo backend e publicação na Base
  principal (migration `298487d00b28`);
- `GET /agents/suggestions`, Base principal associada por padrão ao criar
  Agent e `apply_onboarding_run_id` para aplicar o comportamento do
  onboarding;
- frontend: página "Contar sobre a empresa" em passos, componentes
  compartilhados de onboarding, formulário do Funcionário em etapas; painel
  antigo de onboarding da Base removido.

## 2026-10-27 — Perfil da Empresa, políticas e comportamento do Agent (spec 0003)

- Perfil da Empresa (`company_profiles`, `GET/PUT /companies/me/profile`) com
  completude; chega a todos os Agents pela busca semântica e lexical;
- Políticas visíveis ao cliente (`kind=policy`, `/policies`) substituem as
  Regras da Empresa; rotas `/rules` e `company_rules` removidas;
- Base principal por Company (`is_primary`), onde o Perfil é indexado;
- campos de comportamento e refinamento no Agent, no prompt e no formulário;
- template de onboarding v2 com `target` executável; preview e publicação por
  destino, sem FAQ sintética; v1 só leitura;
- migrations `b141b129d766` (schema) e `68a3dc740060` (dados), ensaiadas em
  cópia do banco de dev;
- frontend: aba Políticas, Perfil em Configurações, comportamento no
  formulário do Agent e onboarding v2.

## 2026-10-27 — Baseline verde (spec 0002)

- suíte do backend verde: 380 aprovados, 0 falhas (antes 348/26), Ruff sem
  avisos, `alembic check` limpo;
- `tests/conftest.py` fixa variáveis de roteamento, provedores e entrega,
  bloqueia a rede do `OllamaProvider` e usa embeddings determinísticos; o
  resultado é o mesmo com o `.env` do exemplo e o de desenvolvimento;
- agenda V1: data numérica e "15 horas" contam como operação, escolher o
  serviço pela primeira vez preserva a oferta, e serviços que cobrem todos os
  termos do cliente geram lista em vez de escolha silenciosa;
- testes de FAQ direta, esclarecimento, agenda V1/V2, Zernio e API alinhados
  ao comportamento atual, sem `skip`/`xfail`.

## 2026-08-25 — Documentação técnica Zernio

- `docs/integrations/ZERNIO.md` ganhou mapa técnico de endpoints, variáveis de
  ambiente, arquivos responsáveis no backend, contrato mínimo dos eventos e
  fluxo de entrega real.

## 2026-08-04 — Knowledge estruturado semântico

- adicionada tabela `structured_knowledge_embeddings` com pgvector/HNSW para
  FAQ, Regras, Produtos e Serviços;
- `KnowledgeBase` ganhou `structured_index_status`,
  `structured_index_version` e `structured_indexed_at`;
- criado endpoint `POST /api/v1/knowledge/bases/{id}/structured-index`;
- criado `make local-index-structured-knowledge-demo` para indexação local;
- `search_structured_knowledge()` passou a mesclar recuperação semântica e
  lexical, mantendo fallback lexical quando embeddings não existirem/falharem;
- edições/publicações de conteúdo estruturado marcam a Base como `pending`;
- a tela de Base mostra aviso e botão `Reindexar agora` para Owner;
- documentação de fluxo de conversa atualizada com o novo caminho de busca.

## 2026-07-08 — Fundação

- FastAPI modular, PostgreSQL e Alembic;
- Company, User, JWT, Owner e Operator;
- Channels e isolamento multi-tenant.

## 2026-07-21 — Funcionários Virtuais e conhecimento

- Agents, agenda, ativação e governança;
- convites e recuperação de senha;
- Bases associadas a Agents;
- regras, FAQ, produtos e serviços;
- preparação de Resend e inventário de ambiente.

## 2026-07-22 — IA e atendimento

- Playground e retrieval;
- Customer, Conversation e Message;
- handoff e pipeline;
- observabilidade de IA;
- outbox, workers e gateway de canais;
- descoberta e adapters iniciais da Zernio.

## 2026-07-23 — Instagram e frontend

- webhook inbound e outbound real no Instagram;
- banco de teste isolado;
- ambiente Docker local;
- React/Vite com autenticação, empresa, equipe e canais;
- Agents, Playground, conhecimento, documentos e Inbox;
- operação protegida do outbox.

## 2026-07-24 — Operação autônoma

- cards de canais da Home;
- retorno explícito do atendimento para a IA;
- modo `zernio_auto`;
- detecção de conhecimento insuficiente com handoff;
- eventos e estados de entrega.

## 2026-07-27 — Conexão e agenda

- recuperação automática de Profile Zernio obsoleto;
- domínio de agendamentos S0/S1;
- API administrativa S2;
- frontend de agenda S3;
- 197 testes no backend e 38 no frontend;
- migration atual `b52e8f1a7c30`.

## 2026-07-27 — Consolidação documental

- criado `README.md` como único ponto de entrada;
- documentação agrupada em produto, arquitetura, estado, roadmap, execução,
  funcionalidades e integrações;
- visão, proposta e regras redundantes consolidadas em `PRODUCT.md`;
- roadmaps de backend/frontend consolidados em `ROADMAP.md`;
- notas de sessão e histórico detalhado substituídos por marcos;
- snapshot bruto da Zernio removido do contexto ativo;
- referências antigas no código e na documentação corrigidas.

## 2026-07-27 — Organização dos testes do frontend

- specs do frontend movidas para `frontend/src/test/specs`;
- estrutura de testes passou a espelhar as áreas do app: app, api, auth e
  features;
- `frontend/src/test/README.md` documenta onde criar novos testes.

## 2026-07-27 — Atalhos de ambiente

- adicionados `make local-restart` e `make prod-restart`;
- ambos reiniciam sem apagar volumes;
- documentação de desenvolvimento atualizada com os novos comandos.

## 2026-07-27 — Agenda conversacional S4 inicial

- pipeline de Conversation passa a interceptar pedidos simples de agenda antes
  do LLM geral;
- `AppointmentDraft` mantém estado por conversa até a confirmação explícita;
- serviços são resolvidos somente das Bases associadas ao Agent;
- slots reais são oferecidos e a reserva confirmada nasce com origem `agent`;
- testes cobrem pedido, escolha de opção e confirmação sem chamar o LLM.

## 2026-07-27 — Respostas instantâneas

- cumprimentos de chegada como “Oi”, “E aí”, “Bom dia” e “Tudo bem?”
  respondem sem provider de IA;
- agradecimentos simples como “Obrigado!” e “Valeu” respondem sem provider de
  IA;
- despedidas como “Tchau”, “Até mais” e “Falou” respondem sem provider de IA;
- Playground e Conversation compartilham o mesmo atalho;
- não há registro de `AIUsageRecord` para essas respostas;
- mensagens operacionais maiores, como “Oi, quero agendar”, seguem para o fluxo
  normal.

## 2026-07-27 — Troca controlada de Channel

- Owner pode alterar o Channel de um Agent já criado;
- Agent pausado pode ser movido livremente para Channel da mesma Company;
- Agent ativo não pode ser movido para Channel que já tenha outro Agent ativo;
- frontend exibe seletor de canal na edição do Agent para Owner.

## 2026-07-27 — Refinos de seleção de agenda

- escolha de slot aceita nome do profissional quando a opção oferecida é única;
- preferência por profissional passa a ser preservada no `AppointmentDraft`;
- períodos simples como manhã, tarde e noite filtram as opções;
- horário explícito posterior substitui o período anterior;
- mensagens como “8 horas com a Ana” selecionam profissional e horário juntos.

## 2026-07-27 — Agenda S4.1: conversa natural

- ofertas de agenda passaram a ser agrupadas por período para não esconder
  horários da tarde/noite;
- preferência por profissional reoferece opções filtradas quando houver mais de
  um horário possível;
- desistência explícita cancela o `AppointmentDraft` e libera a Conversation
  para voltar ao atendimento geral;
- cumprimentos simples durante um `AppointmentDraft` ativo lembram o contexto em
  andamento, sem reoferecer os slots automaticamente;
- mensagens fora do tema durante um rascunho ativo pausam a marcação e pedem
  confirmação explícita para cancelar antes de voltar ao atendimento geral;
- documentação da política conversacional de agenda atualizada.

## 2026-07-27 — Dados demo de conhecimento

- criado seed idempotente de conhecimento para a Barbearia Vintage;
- seed popula regras, FAQ, serviços e produtos em Base existente ou demo;
- adicionados CSVs locais para upload manual e teste de processamento,
  indexação, embeddings e busca semântica.

## 2026-07-27 — Ajustes de conversa real

- cumprimentos compostos como “Olá tudo bem? Boa noite” passam a usar resposta
  instantânea sem consumir LLM;
- tela de detalhe da conversa rola automaticamente para a última mensagem ao
  abrir ou atualizar o histórico.

## 2026-07-27 — Robustez do conhecimento

- busca estruturada ignora mais termos genéricos em perguntas naturais;
- FAQ com correspondência forte recupera a resposta cadastrada quando o modelo
  tenta encaminhar indevidamente por conhecimento insuficiente;
- fallback de conhecimento insuficiente ficou mais curto;
- formulário de Agent ganhou tom por presets e campos livres mais orientados.

## 2026-07-27 — Agenda como recurso configurável

- adicionado `appointments_enabled` ao Agent, desligado por padrão;
- pipeline conversacional só entra no fluxo de agenda quando esse recurso está
  habilitado no Funcionário Virtual;
- formulário de Agent ganhou controle explícito para ligar agendamentos por
  conversa;
- testes cobrem criação/edição do campo e ignoram intenção de agenda quando o
  recurso está desligado.

## 2026-07-28 — Agent Runtime interno

- criada camada `agent_runtime` para decidir o turno do Funcionário Virtual;
- pipeline de Conversations deixou de chamar agenda e AI Engine diretamente;
- agenda conversacional continua capability determinística ligada por
  `appointments_enabled`;
- AI Engine permanece responsável por RAG, prompt, provider, validação e uso;
- validação: Ruff aprovado e 49 testes focados de conversa/agents/agenda
  aprovados.

## 2026-07-28 — Capabilities e memória planejada

- formalizado contrato interno de capabilities do Agent Runtime;
- agenda virou `AppointmentCapability`, mantendo comportamento atual;
- registrada fronteira para adapter futuro do GiroBox;
- documentado plano de memória resumida do Customer sem ativá-la ainda.

## 2026-07-29 — Scheduling Core inicial

- criada fachada `backend/app/scheduling/core.py` para a agenda conversacional;
- políticas de detecção e guardrails movidas para `backend/app/scheduling/policy.py`;
- tipos internos compartilhados foram movidos para `backend/app/scheduling/types.py`;
- sessão de `AppointmentDraft` foi isolada em `backend/app/scheduling/drafts.py`;
- parsing determinístico de data, horário, período, opção, confirmação,
  cancelamento e cortesia foi isolado em `backend/app/scheduling/parser.py`;
- resolução de entidades do rascunho, como serviço, profissional e opção
  ofertada, foi isolada em `backend/app/scheduling/resolver.py`;
- confirmação transacional, conflito e conclusão do rascunho foram isolados em
  `backend/app/scheduling/confirmation.py`;
- mensagens determinísticas do fluxo foram isoladas em
  `backend/app/scheduling/responses.py`;
- adicionados testes unitários focados em parser, slots, resolver, responses,
  drafts e confirmation em `backend/tests/test_scheduling_core_units.py`;
- perguntas gerais de negócio, como horário de funcionamento, foram movidas para
  intenção `business_info_question` no router geral, fora da policy de agenda;
- seleção, filtro e serialização de slots foram isolados em
  `backend/app/scheduling/slots.py`;
- `agent_runtime.__init__` passou a carregar `run_agent_turn` de forma lazy para
  evitar ciclos de import entre intenção, runtime e Scheduling Core;
- `AppointmentCapability` passou a depender da fachada do core, não diretamente
  do motor interno de conversa;
- AI Engine deixou de importar o fluxo conversacional de agenda e usa apenas a
  política pura para impedir simulação de reservas por RAG;
- documentação registra a fronteira para capability precificável, futuro produto
  isolado e adapter GiroBox.

## 2026-07-28 — Handoff específico para agenda desabilitada

- pedidos de agendamento em Agents com `appointments_enabled=false` não caem
  mais no fallback genérico de conhecimento insuficiente;
- runtime responde que não pode realizar agendamentos naquele momento e chama
  atendimento humano;
- nenhuma IA é chamada e nenhum `AppointmentDraft` é criado nesse caso.

## 2026-07-28 — Intenção de agenda ampliada

- detecção passou a cobrir variações como “consegue fazer agendamento?”,
  “posso marcar?”, “quero horário” e “reservar um horário”;
- registrado que o pipeline real de agenda deve ganhar linguagem mais natural
  sem permitir simulação de reserva pelo LLM.

## 2026-07-28 — Linguagem natural no pipeline de agenda

- textos determinísticos de coleta, oferta de slots, confirmação, indisponibilidade
  e retomada de rascunho ficaram mais conversacionais;
- respostas passaram a explicar que consultam agenda real e evitam marcação
  insegura;
- testes cobrem trechos essenciais do novo tom sem depender de frase completa.

## 2026-07-28 — Perfil institucional obrigatório

- seed demo da Barbearia Vintage ganhou FAQs institucionais de “quem somos” e
  “o que oferecemos”;
- retrieval estruturado passou a favorecer FAQ institucional para perguntas como
  “fale sobre a empresa”;
- documentado kit mínimo de entrada: perfil institucional, FAQ, regras,
  serviços, produtos e arquivos CSV recomendados.

## 2026-07-28 — Intent Router inicial

- criado `AgentIntent` e roteador determinístico no Agent Runtime;
- saudações, agradecimentos e despedidas passaram a compartilhar a mesma
  classificação usada antes das capabilities;
- agenda diferencia pergunta informativa de pedido operacional;
- pergunta como “Vocês trabalham com agendamento ou ordem de chegada?” segue
  para Knowledge/RAG, mesmo com agenda desabilitada;
- registrado gancho para futuro modelo pequeno de classificação de intenção.

## 2026-07-28 — Classificador opcional de intenção

- preparado classificador LLM opcional antes das capabilities;
- `INTENT_CLASSIFIER_MODEL` fica separado de `OLLAMA_CHAT_MODEL`, permitindo
  usar um modelo pequeno para intenção e um modelo maior para resposta/RAG;
- padrão sugerido: `qwen3.5:4b` para intenção e `gpt-oss:120b` para chat;
- classificador fica desligado por padrão e reutiliza `OLLAMA_API_KEY` quando
  `INTENT_CLASSIFIER_API_KEY` estiver vazio;
- falhas, JSON inválido ou baixa confiança voltam para o roteador determinístico;
- adicionados testes unitários para classificador ligado, desligado, baixa
  confiança e payload inválido.

## 2026-07-28 — Intent embeddings

- adicionada camada opcional de classificação semântica por exemplos vetoriais;
- exemplos ficam versionados em `agent_runtime/intent_embeddings.py`;
- camada roda depois das intenções determinísticas óbvias e antes do LLM pequeno;
- decisão exige similaridade mínima e margem contra a segunda melhor intenção;
- falhas no provider de embeddings voltam para o fluxo determinístico/LLM;
- `.env.example` ganhou `INTENT_EMBEDDINGS_ENABLED`,
  `INTENT_EMBEDDINGS_MIN_SIMILARITY` e `INTENT_EMBEDDINGS_MARGIN`;
- testes cobrem decisão por embedding e rejeição por margem insuficiente.

## 2026-07-28 — Calendário lateral de agendamentos

- página de Agendamentos ganhou calendário lateral no tema do GuildBox;
- calendário busca os agendamentos do mês exibido e marca dias com reservas;
- clique em um dia filtra a lista principal para aquela data;
- limpar filtro retorna ao intervalo padrão de hoje até 30 dias;
- navegação mensal preserva filtros de profissional e estado;
- frontend validado com build e suíte de testes.

## 2026-07-28 — Refinos da agenda lateral

- botão “Limpar filtro” do calendário aparece somente quando um dia está
  selecionado;
- contador de agendamentos da lista deixou de ficar espremido pelos filtros;
- cards de agendamento exibem contato do cliente e canal de origem quando
  houver conversa vinculada;
- API de agendamentos passou a expor snapshots de canal derivados da conversa.

## 2026-07-28 — Handle amigável do Instagram em agendamentos

- Customer passou a guardar `external_username` separado do ID técnico externo;
- webhook Zernio `message.received` captura `sender.username`;
- envio continua usando `external_customer_id`, preservando o identificador
  técnico necessário ao provider;
- agendamentos criados pela conversa preferem `@username` no contato do cliente;
- API de agendamentos também prefere `@username` quando o Customer vinculado já
  tiver handle salvo, mesmo para snapshots antigos;
- migration aplicada nos bancos locais de desenvolvimento e teste.

## 2026-07-28 — Modal de detalhe de agendamento

- modal de detalhe da agenda foi refinado para evitar overflow horizontal;
- status passou a ocupar linha própria no cabeçalho do detalhe;
- campos de profissional, contato, canal, origem e fuso ficaram em cards
  compactos;
- contato continua usando `@username` quando disponível e ID técnico apenas como
  fallback.

## 2026-07-29 — Robustez de intenção e agenda real

- intent router passou a reconhecer pedidos como “fazer outro agendamento”;
- pipeline de agenda passou a entender datas no formato “dia 30”;
- pedidos de agendamento classificados mas não tratados deixam de cair no LLM
  geral para evitar simulação de reserva;
- consulta “meu agendamento” passou a verificar agendamentos confirmados reais
  do Customer antes de responder;
- busca lexical expande “funcionamento” para favorecer FAQ de horário de
  atendimento;
- testes cobrem novo pedido de agenda, consulta de agendamento existente e busca
  por horário de funcionamento.

## 2026-07-29 — Limpeza de agenda e paginação do outbox

- agendamentos cancelados agora podem ser excluídos permanentemente pelo Owner;
- agendamentos confirmados continuam exigindo cancelamento antes da exclusão;
- tela de Agendamentos ganhou confirmação própria para excluir registros
  cancelados;
- endpoints do outbox passaram a aceitar `offset`, mantendo `limit`;
- aba Operação passou a carregar entregas em páginas de 20 itens;
- filtros de estado e busca por cliente, canal ou mensagem funcionam junto com a
  paginação.

## 2026-07-29 — Documentação do fluxo conversacional

- criado `docs/features/CONVERSATION_FLOW.md` como mapa de manutenção;
- documentada a diferença entre intenção determinística, intent embeddings e
  LLM pequeno classificador;
- registrada a ordem real de parada: capabilities antes do AI Engine, busca
  estruturada antes de documentos vetoriais;
- explicada a diferença entre RAG amplo e RAG vetorial de documentos;
- Architecture e Knowledge passaram a apontar para o novo documento.

## 2026-07-29 — Transparência do Agent e oferta de humano

- criada intenção `agent_identity_question` para perguntas como “você é virtual?”;
- Agent responde de forma padronizada que é assistente virtual não humano;
- falta de conhecimento comum deixou de acionar humano automaticamente;
- nesses casos, o Agent pergunta se o cliente quer atendimento humano;
- confirmação simples como “pode chamar” move a conversa para `waiting_human`;
- pedido explícito de atendente humano continua acionando handoff direto;
- frontend ganhou rótulos para oferta, aceite e solicitação de humano.

## 2026-07-29 — FAQ direta e entrada de agenda

- FAQ estruturada com correspondência forte passa a responder antes do modelo;
- isso evita handoff/oferta de humano quando a fonte correta já foi recuperada;
- pedido “quero fazer um agendamento” passou a ser reconhecido pelo motor
  determinístico de agenda;
- alinhado o roteador de intenção com a checagem interna do scheduling.

## 2026-07-29 — Respostas curtas e recusa de atendimento humano

- adicionadas intenções `acknowledgement` e `clarification_request`;
- mensagens como “tá certo” e “não entendi” deixam de cair em RAG aleatório;
- oferta de atendimento humano agora aceita confirmação ou recusa explícita;
- “não precisa” mantém a conversa aberta com a IA e não dispara busca de FAQ;
- documentado o comportamento em `docs/features/CONVERSATION_FLOW.md`.

## 2026-07-29 — FAQ de horário com linguagem informal

- busca lexical passou a tratar `vcs` como ruído de conversa;
- pergunta “horário de funcionamento de vcs” passa a bater melhor com FAQ de
  “horário de atendimento”;
- adicionado teste para garantir resposta direta de FAQ sem chamar o modelo
  quando a fonte forte já está cadastrada.

## 2026-07-29 — Entrada robusta no fluxo de agenda

- pedido “posso fazer um agendamento com vcs?” passou a abrir o pipeline
  determinístico de agenda;
- capability de agenda agora reaproveita a intenção já classificada para iniciar
  o `AppointmentDraft`;
- mensagens seguintes com serviço, data, período ou horário permanecem no draft
  aberto e não caem no RAG geral;
- teste cobre o fluxo em três mensagens até a oferta/confirmação de horário.

## 2026-07-29 — Rerank de intenção com score e margem

- `classify_intent_decision()` passou a montar candidatos pontuados de intenção;
- roteador determinístico, intent embeddings e LLM pequeno agora competem por
  score antes da intenção final;
- adicionadas variáveis `INTENT_DECISION_MIN_SCORE` e
  `INTENT_DECISION_MARGIN`;
- exemplos vetoriais de intenção foram enriquecidos para agendamento,
  reunião e reserva;
- documentação do fluxo conversacional passou a explicar score, margem e
  fallback determinístico.

## 2026-07-29 — Agendamento sem simulação por RAG

- pedido “gostaria de realizar um agendamento” passou a abrir agenda
  determinística;
- “pode prosseguir”, “pode seguir” e “pode continuar” passaram a confirmar
  agendamentos quando há slot selecionado;
- horário exato sem preferência por profissional agora seleciona o primeiro slot
  disponível para não travar em empate equivalente;
- exemplos vetoriais de intenção receberam variações de “gostaria de realizar”
  e “fazer uma reserva”;
- teste cobre o fluxo para garantir que a conversa não cai no RAG nem cria
  resposta simulada de agendamento.

## 2026-07-29 — Guardrail transacional de agenda

- capability de agenda passou a bloquear mensagens com cheiro forte de operação
  antes do AI/RAG geral;
- agenda desabilitada também bloqueia simulação e chama humano quando a mensagem
  parece tentativa de marcar horário;
- AI Engine ganhou trava final para não gerar resposta transacional caso uma
  mensagem de agenda escape da capability;
- criada estrutura `AppointmentExtraction` para centralizar extração
  determinística de data, horário, período, confirmação e cancelamento;
- frase única com serviço, data e horário passa a iniciar agenda real e pode
  confirmar `Appointment` sem acionar modelo;
- documentação de Conversa e Scheduling passou a tratar agenda como operação
  transacional, não resposta gerada.

## 2026-07-29 — Extractor opcional de agenda por JSON

- criado `backend/app/scheduling/extractor.py` para extrair parâmetros de agenda
  com modelo pequeno, sem autoridade para criar reservas;
- adicionadas variáveis `APPOINTMENT_EXTRACTOR_*` no `.env.example` e config;
- `AppointmentExtraction` passou a aceitar sugestão externa e enriquecer o
  parser determinístico;
- falha de provider, JSON inválido ou baixa confiança são ignorados com fallback
  local;
- testes cobrem parsing do JSON e uso do extractor sem acionar AI/RAG geral.

## 2026-07-29 — Correções de agenda: fuso, opções e agradecimento

- confirmação final de agendamento passou a formatar horário no timezone salvo
  do Appointment, evitando exibir UTC como horário local;
- lista de opções passou a alternar profissionais para não enviesar visualmente
  sempre para o primeiro cadastrado;
- agradecimentos compostos como “tá bem, obrigado” passaram a ser resposta
  instantânea sem RAG;
- testes cobrem diversidade de profissionais, horário confirmado no fuso local e
  agradecimento pós-agendamento sem chamada ao modelo.

## 2026-07-29 — Depuração e equilíbrio do demo de agenda

- mensagens curtas como “legal”, “bacana” e “massa” passaram a ser tratadas como
  fechamento curto, sem RAG nem oferta de humano;
- busca estruturada ganhou expansão para estacionamento/carro/vagas;
- seed da Barbearia Vintage passou a criar vínculos básicos de agenda para
  Ana/Rafael, evitando demo enviesado apenas para Ana;
- serviços duplicados por nome são deduplicados na conversa, preferindo o item
  com maior cobertura operacional de profissionais;
- adicionado `make local-debug-agent-message MESSAGE="..."` para depurar
  intenção, ranking, captura de agenda e fontes sem enviar mensagem.

## 2026-07-30 — Short-circuit social com dominância

- cumprimentos, agradecimentos, despedidas, confirmações curtas e pedidos de
  explicação só travam a decisão quando dominam a mensagem inteira;
- frases mistas como “obrigado, mas quero cancelar meu horário” deixam de cair
  em `thanks` e seguem para intenção operacional;
- `deterministic_locked` no debug passou a representar apenas atalhos realmente
  puros para intenções sociais;
- testes cobrem mistura entre ato social e agendamento/humano.

## 2026-07-30 — Intent Decision Policy calibrada

- rerank de intenção passou a calibrar score por origem: determinístico forte,
  determinístico fraco, embeddings e LLM pequeno;
- Qwen/classificador pequeno só é chamado quando determinístico e embeddings
  não bastam para uma decisão segura;
- políticas por intenção passaram a exigir mais score/margem para ações de
  maior efeito, como criação/consulta de agenda e pedido humano;
- criada intenção `clarification_required` para empates ou baixa confiança em
  intenções de risco;
- debug de mensagem passou a exibir score bruto e score calibrado por candidato.

## 2026-07-30 — Avaliação versionada de 50 intenções

- criado `backend/evaluations/intent_cases_50.json` com 50 mensagens esperadas;
- adicionado runner `backend/scripts/evaluate_intents.py` sem chamada de LLM;
- `make local-eval-intents` mostra taxa de sucesso, falhas, fonte da decisão e
  frequência em que o LLM seria necessário;
- avaliação inicial passou 50/50 com LLM estimado em 8/50 casos;
- criado teste pytest espelhando a bateria para quando o ambiente tiver pytest.

## 2026-07-30 — Debug pontual da avaliação de intenção

- `evaluate_intents.py` ganhou filtros `--id` e `--group`;
- opção `--show-candidates` mostra ranking, score calibrado, score bruto e
  margem de origem;
- documentação registra como depurar uma frase real e como avaliar um único
  caso dos 50 testes versionados.

## 2026-07-30 — Contexto melhor para perguntas de preço

- perguntas sobre preço/valor/custo passaram a priorizar fontes de catálogo com
  preço cadastrado antes de FAQs institucionais;
- FAQ direta não pula mais o LLM em perguntas de preço, deixando o modelo montar
  resposta natural com as fontes já filtradas;
- prompt do AI Engine orienta o modelo a priorizar catálogo em perguntas
  comerciais e não copiar textos internos literalmente;
- quando o provider de IA cai, perguntas de preço com catálogo forte recebem
  fallback curto com nome e valor cadastrados, sem chamar humano à toa;
- debug das frases “Você tem os valores do corte masculino?” e “Quanto tá o
  corte masculino?” passou a listar serviços antes das FAQs genéricas.

## 2026-07-30 — Compatibilidade de chat com Ollama Cloud

- chamada ao Ollama deixou de enviar o contexto inteiro como única mensagem
  `system`;
- adapter agora envia um `system` curto de segurança e o contexto completo como
  `user`, formato aceito pelo `gpt-oss:120b`;
- teste real com `OLLAMA_API_KEY`/`OLLAMA_CHAT_MODEL` respondeu `ok guildbox`;
- pipeline real respondeu “Quanto tá o corte masculino?” com preço do catálogo,
  sem handoff e sem warning.

## 2026-07-30 — Serviço de agenda por linguagem natural

- resolvedor de agenda passou a comparar texto do cliente com nome, descrição,
  categoria e observações dos serviços agendáveis;
- solução é genérica para qualquer nicho e não usa termos fixos de barbearia;
- quando há vencedor claro, o rascunho seleciona o serviço sem exigir nome
  exato;
- quando há empate, o Agent apresenta opções parecidas numeradas e aceita o
  número como escolha do serviço;
- validação local com “Quero o corte masculino” gerou opções “Combo corte e
  barba” e “Corte clássico”, e responder “2” selecionou “Corte clássico”.

## 2026-07-30 — Cancelamento de rascunho e FAQ de agenda

- capabilities determinísticas passaram a rodar antes do fallback
  `clarification_required`, preservando cancelamento de `AppointmentDraft`
  ativo;
- frases como “quero cancelar o agendamento” e “não quero continuar com o
  agendamento” encerram a tentativa em aberto;
- perguntas informativas de agenda/ordem de chegada passaram a priorizar FAQs
  específicas em vez de FAQs institucionais;
- debug de “ordem de chegada ou agendamento” passou a listar a FAQ específica
  em primeiro lugar com score 1.000.

## 2026-07-31 — Avatares dos Funcionários Virtuais

- criado campo `avatar_id` no Agent, com migration e default seguro para
  registros existentes;
- criação e edição de Funcionários Virtuais agora permitem escolher entre os
  avatares PNG versionados em `frontend/src/assets/icons`;
- Home, lista de Funcionários, detalhe e Playground renderizam o avatar
  escolhido quando o objeto do Agent está disponível;
- validação: `npm run build`, teste do formulário de Agent e `compileall` dos
  arquivos Python alterados passaram.

## 2026-07-31 — Página de Canais em formato de cards por plataforma

- a tab de Canais passou a exibir cards visuais inspirados na referência, com
  Instagram real vindo do backend e WhatsApp/Telegram como plataformas
  representativas ainda indisponíveis;
- cards do Instagram mostram estado real de conexão, usuário externo quando
  disponível e levam para o detalhe do canal;
- mantido card tracejado de “Conectar novo canal” para orientar expansão futura;
- validação: `npm run build` do frontend passou.

## 2026-07-31 — Home com status real do Agent e lista visual de equipe

- cards de “Seus canais” passaram a considerar também o status do Funcionário
  Virtual: canal conectado com Agent pausado aparece como “Pausado”;
- atividade do canal agora diferencia pronto para atender, atendimento pausado e
  aguardando conexão;
- seção “Funcionários Virtuais” foi aproximada da referência com linhas-card,
  avatar, badge, status, canal, atividade e atalho para configurar;
- adicionado card tracejado para criar novo Funcionário Virtual;
- validação: `npm run build` do frontend passou.

## 2026-08-01 — Scheduling Agent V2: fundação paralela

- criada a documentação `docs/features/SCHEDULING_AGENT_V2.md` para registrar a
  estratégia de um agente especialista de agenda, sem avatar público, capaz de
  assumir temporariamente a conversa e devolver o controle ao Funcionário
  Virtual principal;
- criado o pacote inicial `backend/app/scheduling/agent_v2/` com tipos,
  system prompt próprio e fachada `start_or_continue`;
- adicionadas variáveis `SCHEDULING_ENGINE_VERSION` e `SCHEDULING_AGENT_V2_*`
  em `Settings` e no `backend/.env.example`;
- a V1 não foi removida nem alterada: `SCHEDULING_ENGINE_VERSION=v1` permanece
  como padrão e a V2 ainda não está conectada ao runtime.

## 2026-08-01 — Scheduling Agent V2: sessão persistida

- criada a tabela `scheduling_agent_sessions` para representar o switch
  temporário de controle entre o Funcionário Virtual principal e o especialista
  de agenda;
- adicionado índice único parcial para impedir mais de uma sessão V2 ativa na
  mesma conversa;
- criado `backend/app/scheduling/agent_v2/sessions.py` com abertura, atualização
  e fechamento terminal da sessão;
- adicionada variável `SCHEDULING_AGENT_V2_SESSION_TTL_MINUTES`;
- a V2 segue desligada do runtime; próximo passo é criar o adapter GuildBox de
  disponibilidade/criação antes de ligar a flag.

## 2026-08-01 — Scheduling Agent V2: adapter GuildBox

- criado `backend/app/scheduling/agent_v2/adapters.py` com contratos neutros
  para itens reserváveis, slots e criação de reserva;
- criado `GuildBoxSchedulingAdapter`, reaproveitando a agenda interna atual para
  listar serviços agendáveis, consultar slots reais e criar agendamentos
  confirmados;
- criação pelo adapter preserva as proteções de `AppointmentCreateCommand`:
  origem `agent`, conversa, cliente, agente principal e mensagem inbound de
  confirmação;
- adicionados testes unitários para mapear serviços, slots e comando de criação;
- a V2 segue desligada do runtime; próximo passo é ligar o switch controlado por
  `SCHEDULING_ENGINE_VERSION=v2`.

## 2026-08-01 — Scheduling Agent V2: switch no runtime

- runtime passou a escolher entre `AppointmentCapability` V1 e
  `AppointmentCapabilityV2` pela variável `SCHEDULING_ENGINE_VERSION`;
- a V2 abre ou continua `scheduling_agent_sessions` quando há intenção forte de
  agendamento e mantém perguntas informativas fora da agenda quando não existe
  sessão ativa;
- `appointments_enabled=false` continua bloqueando pedidos operacionais e
  encaminhando para humano;
- adicionados testes unitários para seleção V1/V2, abertura de sessão e
  preservação de perguntas de negócio fora do especialista;
- a resposta da V2 ainda é determinística; próximo passo é conectar o modelo do
  Scheduling Agent V2 para produzir decisões estruturadas.

## 2026-08-01 — Scheduling Agent V2: decisão estruturada por modelo

- adicionado provider dedicado `build_scheduling_agent_v2_provider`, reutilizando
  `OLLAMA_API_KEY/OLLAMA_BASE_URL` quando as variáveis específicas da V2 ficarem
  vazias;
- `start_or_continue` agora tenta obter uma decisão JSON do modelo especialista
  e valida `state`/`action` antes de aceitar a resposta;
- respostas inválidas, falhas do provider ou ausência de credencial caem em
  fallback determinístico seguro com warning `scheduling_v2_model_fallback`;
- adicionados testes para decisão válida do modelo e fallback com JSON inválido;
- a V2 ainda não executa ações do modelo para consultar slots/criar reservas; o
  próximo passo é transformar `action` estruturada em chamadas ao adapter.

## 2026-08-01 — Scheduling Agent V2: execução segura de offer_slots

- `AppointmentCapabilityV2` passou a executar `action=offer_slots` quando o
  payload validado contém `service_id` e `target_date`;
- a disponibilidade é consultada pelo `GuildBoxSchedulingAdapter`, então o
  modelo não inventa horários: ele apenas solicita a ação;
- payload inválido pede novamente serviço/data; falha na consulta encaminha para
  humano com warning `scheduling_v2_slot_lookup_failed`;
- quando há slots, a sessão vai para `offering_slots` e a resposta lista opções
  reais para o cliente escolher;
- adicionado teste de runtime para garantir que o adapter é chamado e a sessão
  é atualizada corretamente;
- criação/confirmação de reserva ainda não foi ligada na V2.

## 2026-08-01 — Scheduling Agent V2: memória de slots e escolha do cliente

- `scheduling_agent_sessions` passou a reconstruir `SchedulingAgentMemory` a
  partir do JSONB persistido;
- `offered_slots` e `selected_slot` agora fazem parte da memória V2;
- o runtime persiste os slots reais ofertados após `offer_slots`;
- quando a sessão está em `offering_slots`, uma resposta direta como número da
  opção, horário ou profissional é resolvida sem chamar o modelo;
- ao escolher um slot, a sessão muda para `awaiting_confirmation` e o cliente
  recebe pedido explícito de confirmação;
- adicionado teste garantindo que o modelo não é chamado na escolha direta e que
  `selected_slot` fica persistido;
- a criação efetiva da reserva ainda segue pendente.

## 2026-08-01 — Scheduling Agent V2: seleção natural de horário

- adicionada a ação `select_slot` ao contrato do Scheduling Agent V2;
- o prompt agora orienta o modelo a usar `select_slot` para interpretar respostas
  naturais de escolha, sem criar reserva;
- o runtime valida `select_slot` somente contra `offered_slots` já persistidos;
- atalhos determinísticos continuam existindo para respostas óbvias, mas frases
  como “pode ser esse mesmo” podem passar pelo modelo especialista;
- adicionado teste garantindo que `select_slot` vindo do modelo muda a sessão
  para `awaiting_confirmation` e persiste `selected_slot`;
- criação da reserva segue bloqueada até confirmação explícita.

## 2026-08-01 — Scheduling Agent V2: criação após confirmação

- `AppointmentCapabilityV2` agora cria a reserva real quando o cliente confirma
  explicitamente um `selected_slot`;
- slots ofertados passaram a carregar `service_id`, permitindo criar a reserva
  sem depender de inferência posterior;
- confirmações diretas como “sim, pode confirmar” são resolvidas sem chamar o
  modelo, e confirmações naturais podem usar `action=create_appointment` desde
  que já exista slot validado na memória;
- a criação usa `GuildBoxSchedulingAdapter` e `idempotency_key` baseada no ID da
  mensagem inbound para reduzir risco de duplicidade por retry de webhook;
- falhas de validação/criação movem a sessão para `needs_human` em vez de
  simular sucesso;
- validação: `ruff check` nos arquivos alterados e `pytest` focado no Scheduling
  Agent V2 com 17 testes passando;
- próximo passo: testar o fluxo V2 ponta a ponta em ambiente local com
  `SCHEDULING_ENGINE_VERSION=v2` e depois ampliar cenários de cancelamento,
  remarcação e mudança de assunto.

## 2026-08-01 — Scheduling Agent V2: normalização operacional

- a memória V2 passou a guardar `service_id` além de `service_name`;
- o runtime agora normaliza sinais claros da fala do cliente antes do modelo:
  serviço/reservável, datas como “dia 05”, “quarta-feira” ou `05/08/2026`,
  período e horário;
- o prompt do especialista recebe `timezone` e data local atual para reduzir
  ambiguidade em datas relativas;
- quando a memória já tem serviço e data, o backend força `offer_slots` mesmo que
  o modelo responda com uma pergunta genérica;
- slots podem ser filtrados por período, como “pela tarde”, antes de serem
  apresentados ao cliente;
- validação: `ruff check` nos arquivos alterados e `pytest` focado no Scheduling
  Agent V2 com 19 testes passando;
- próximo passo: testar novamente no Instagram/Zernio com
  `SCHEDULING_ENGINE_VERSION=v2` e observar principalmente serviço ambíguo,
  mudança de período e confirmação final.

## 2026-08-01 — Reset de memória encerra sessão Scheduling V2

- identificado que o botão “Resetar memória” limpava o histórico usado pelo
  agente geral, mas não encerrava uma `scheduling_agent_session` ativa;
- `reset_memory` agora fecha a sessão V2 ativa como `abandoned`, devolvendo o
  controle ao fluxo normal na próxima mensagem;
- adicionado teste de integração cobrindo reset de memória com sessão V2 ativa;
- validação local: `ruff check` passou e testes sem banco do Scheduling V2
  passaram com 19 testes; o teste de integração não pôde ser executado nesta
  sessão porque o Postgres de teste em `localhost:5434` não estava acessível.

## 2026-08-01 — Scheduling V2 responde catálogo mínimo

- o Scheduling Agent V2 passou a receber catálogo enriquecido dos serviços
  agendáveis: descrição, preço, moeda e duração;
- perguntas de pré-agendamento, como valor ou duração do serviço, agora podem ser
  respondidas dentro do V2 sem devolver automaticamente ao agente principal;
- quando o período solicitado não tem horário, mas o dia tem disponibilidade em
  outro período, a V2 oferece essas alternativas reais em vez de repetir apenas
  “não encontrei horários”;
- adicionado gancho para responder “quais dias disponíveis?” consultando os
  próximos dias quando já houver serviço escolhido;
- validação: `ruff check` passou e testes focados do Scheduling V2 passaram com
  21 testes.

## 2026-08-01 — Scheduling V2: horário exato e seleção exibida

- corrigido o caso em que a V2 exibia mais opções ao cliente do que persistia em
  `offered_slots`, impedindo escolhas por opções posteriores da lista;
- a listagem e a memória agora usam a mesma amostra de até 8 slots;
- quando o cliente pede um horário específico, como “17h”, a V2 consulta uma
  janela maior, tenta encontrar o horário exato e, se não houver, informa isso e
  oferece alternativas reais;
- a extração de horário ficou mais conservadora para não confundir expressões
  como “dia 05” com “05:00”;
- a seleção por linguagem natural agora prioriza `profissional + horário`, como
  “Rafael às 13:45”, antes de aceitar apenas o horário;
- os slots ofertados agora carregam `service_name`, e as mensagens de seleção e
  confirmação recapitulam também o serviço, não apenas data, hora e profissional;
- validação: `ruff check` passou e testes focados do Scheduling V2 passaram com
  22 testes.

## 2026-08-01 — Scheduling V2: cancelamento real confirmado

- adicionada memória separada para cancelamento de agendamentos confirmados:
  `offered_appointments` e `selected_appointment`;
- o adapter GuildBox agora lista agendamentos confirmados futuros do cliente da
  conversa e cancela a reserva mudando o status para `cancelled`;
- a V2 diferencia “cancelar tentativa de agendamento” de “cancelar meu
  agendamento já feito”;
- quando encontra um agendamento, a V2 recapitula serviço, data, hora e
  profissional e só cancela após confirmação explícita, como “sim, cancelar”;
- se não encontrar agendamento confirmado do cliente, encaminha para atendimento
  humano em vez de fingir sucesso;
- validação: `ruff check` passou e testes focados do Scheduling V2 passaram com
  24 testes.

## 2026-08-01 — Scheduling V2: consulta de agendamentos do cliente

- o classificador agora reconhece perguntas como “quais agendamentos eu tenho?”,
  “tenho algum horário marcado?” e “ver meus agendamentos” como consulta de
  agenda;
- a V2 consulta agendamentos confirmados futuros do próprio cliente da conversa e
  recapitula serviço, data, hora e profissional;
- se não encontrar reserva futura, informa com segurança e oferece chamar humano,
  sem fazer handoff automático;
- testes unitários do classificador foram marcados como `no_db`, pois não
  precisam abrir conexão com Postgres;
- validação: `ruff check` passou e testes focados de intenção/Scheduling V2
  passaram com 39 testes.

## 2026-08-01 — Scheduling V2: execução real de listagem pelo modelo

- corrigido o caminho em que o modelo retornava `action=list_appointments`, mas o
  runtime ainda não executava a consulta real;
- frases contextuais como “quais os que eu tenho já agendado?” agora entram como
  consulta de agenda;
- quando uma sessão V2 ativa recebe resposta curta como “quais são?” e o modelo
  pede listagem, o backend troca a resposta genérica pela lista real de
  agendamentos confirmados futuros do cliente;
- validação: `ruff check` passou e testes focados de intenção/Scheduling V2
  passaram com 40 testes.

## 2026-08-04 — Knowledge Onboarding e RAG natural

- criada a arquitetura `docs/features/KNOWLEDGE_ONBOARDING_AND_RAG.md` para
  orientar como uma empresa deve alimentar o Funcionário Virtual por onboarding
  guiado, sem depender de PDFs ou FAQ perfeito;
- registrada a separação entre conhecimento geral e agendamento: agenda continua
  como skill/transação própria, fora do corte de conhecimento inicial;
- definido que Perfil, FAQ, Regras, Produtos e Serviços devem continuar
  estruturados, mas podem gerar fontes semânticas para respostas mais naturais
  com modelo;
- `KNOWLEDGE.md`, `CONVERSATION_FLOW.md` e `ROADMAP.md` agora apontam para essa
  evolução;
- validação: documentação revisada localmente; sem alteração de código runtime.

## 2026-08-04 — K2: schema do onboarding de conhecimento

- detalhado o schema proposto para onboarding com templates globais versionados,
  runs por Company/Base e publications auditáveis;
- cada pergunta do formulário passa a ter `code` estável, tipo, validação e
  destino de publicação;
- definidos destinos: perfil institucional, FAQ, Regras, Produtos, Serviços e
  fontes semânticas futuras;
- definidos blocos mínimos do template `default_business_v1`: identidade,
  informações essenciais, comportamento do Agent, serviços, produtos e FAQ
  guiado;
- documentados preview antes de publicar, completude mínima, idempotência de
  republicação e relação futura com embeddings;
- validação: documentação revisada localmente; sem alteração de código runtime.

## 2026-08-04 — K3: publicação do onboarding em Knowledge

- criadas tabelas/modelos para templates, runs e publications do onboarding de
  conhecimento;
- adicionado builder de preview para transformar respostas guiadas em Regras,
  FAQ, Produtos e Serviços;
- adicionados endpoints para criar/listar/consultar/atualizar runs, recalcular
  preview e publicar em uma Knowledge Base existente;
- publicação cria ou atualiza itens estruturados, evita duplicidade simples em
  Produtos/Serviços por nome e rastreia FAQ/Regras por `source_code`;
- Google Forms foi descartado como caminho do produto; o onboarding passa a ser
  planejado como fluxo interno do GuildBox;
- validação: `pytest -q tests/test_knowledge_onboarding.py` com 2 testes
  aprovados e `ruff check` aprovado nos arquivos alterados.

## 2026-08-04 — K4.0: perguntas de onboarding editáveis por arquivo

- criado `backend/app/knowledge/onboarding_templates/default_business_v1.json`
  como fonte da verdade para seções, perguntas, ajuda, tipo de campo,
  obrigatoriedade, opções e destinos de publicação;
- adicionado loader validado para impedir JSON inválido e códigos duplicados;
- adicionados endpoints `GET /knowledge/onboarding-templates` e
  `GET /knowledge/onboarding-templates/{template_code}`;
- criação de onboarding run passa a validar se o template e sua versão existem;
- frontend ganhou tipos e cliente HTTP para consultar o template, sem duplicar
  perguntas no React;
- validação prevista: testes de onboarding devem validar o template antes de
  qualquer tela consumir essas perguntas.

## 2026-08-04 — K4.1: primeira tela interna de onboarding

- adicionada aba `Onboarding` no detalhe da Base de Conhecimento;
- frontend carrega perguntas do template via API, renderiza por seção e salva
  respostas em `onboarding-runs`;
- tela permite gerar preview e publicar o conteúdo em Regras, FAQ, Produtos e
  Serviços;
- após publicar, a Base é recarregada para refletir o conteúdo gerado;
- campos complexos `services`, `products` e `faqs` usam JSON orientado neste
  corte inicial para validar o fluxo ponta a ponta antes dos campos repetíveis;
- validação: backend `pytest -q tests/test_knowledge_onboarding.py`, Ruff
  focado, frontend `npm test -- --run src/test/specs/api/knowledge.test.ts` e
  `npm run build` aprovados.

## 2026-08-04 — K4.2: campos repetíveis no onboarding

- substituídos os campos JSON crus de `services`, `products` e `faqs` por
  componentes repetíveis na aba `Onboarding`;
- FAQ agora possui cartões com pergunta e resposta;
- Serviços agora possuem campos de nome, categoria, descrição, preço, duração e
  marcação de exigência de agendamento;
- Produtos agora possuem campos de nome, categoria, descrição, preço, SKU/código
  e unidade;
- o frontend continua serializando internamente para o mesmo formato de
  `answers`, preservando o contrato dos endpoints já implementados;
- validação: `npm test -- --run src/test/specs/api/knowledge.test.ts` e
  `npm run build` aprovados.

## 2026-08-04 — K4.3: revisão após publicação

- a aba `Onboarding` agora mostra a execução publicada mais recente quando não
  existe rascunho aberto;
- execuções publicadas ficam somente leitura e exibem o botão `Criar nova
  revisão`;
- a nova revisão reaproveita as respostas da publicação anterior, mantendo o
  histórico intacto e voltando ao fluxo normal de rascunho, preview e publicação;
- preview de Produtos e Serviços passou a exibir detalhes úteis para revisão,
  como categoria, preço, duração, disponibilidade e exigência de agendamento;
- validação: `npm test -- --run src/test/specs/api/knowledge.test.ts` e
  `npm run build` aprovados.

## 2026-08-04 — K4.4: validação visual de obrigatórios

- a aba `Onboarding` passou a calcular campos obrigatórios pendentes pelo
  template carregado;
- salvar rascunho, gerar preview e publicar agora são bloqueados na UI quando
  faltam campos essenciais;
- campos pendentes recebem destaque visual e um alerta lista quais respostas
  precisam ser preenchidas;
- publicação agora salva as respostas atuais antes de publicar, evitando publicar
  dados antigos caso o usuário edite e clique direto em `Publicar na Base`;
- adicionado tom `warning` ao componente `Alert`;
- validação: `npm test -- --run src/test/specs/api/knowledge.test.ts` e
  `npm run build` aprovados.

## Próximo marco

K4.5: preparar o preview para edição item a item antes de publicar e/ou mostrar
diff contra o conteúdo já existente na Base.

## Regra para novos registros

Adicionar somente um bloco curto por marco concluído: resultado, proteção
relevante, validação e próximo passo. Detalhes operacionais pertencem ao
documento da funcionalidade e ao histórico do Git.
