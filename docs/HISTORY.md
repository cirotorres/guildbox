# GuildBox — Histórico resumido

Este arquivo registra marcos, não instruções. Estado vigente:
[STATE.md](STATE.md).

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
  Instagram real vindo do backend e WhatsApp/Messenger como plataformas
  representativas ainda indisponíveis;
- cards do Instagram mostram estado real de conexão, usuário externo quando
  disponível e levam para o detalhe do canal;
- mantido card tracejado de “Conectar novo canal” para orientar expansão futura;
- validação: `npm run build` do frontend passou.

## Próximo marco

S4.2: agrupar a Operação por conversa/canal e validar a agenda pelo
Instagram/Zernio.

## Regra para novos registros

Adicionar somente um bloco curto por marco concluído: resultado, proteção
relevante, validação e próximo passo. Detalhes operacionais pertencem ao
documento da funcionalidade e ao histórico do Git.
