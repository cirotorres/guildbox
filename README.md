# GuildBox

Plataforma SaaS multiempresa para pequenas empresas criarem e operarem
Funcionários Virtuais em canais de atendimento. O primeiro canal validado é o
Instagram via Zernio.

## Visão técnica

- Backend: Python 3.12+, FastAPI, SQLAlchemy e Alembic.
- Frontend: React, TypeScript e Vite.
- Dados: PostgreSQL 16 + pgvector; Redis/Dramatiq para tarefas assíncronas.
- IA: Ollama local/remoto ou API OpenAI-compatible, com configuração independente
  para chat, planner, agenda V2 e embeddings.
- Integrações: Zernio (Instagram) e Resend opcionais para execução local;
  storage local para documentos.

## Executar localmente

**Workspace Linux sem internet/Docker:** consulte o [Guia de preparação e avaliação](docs/GUIA-WORKSPACE.md), com índice, exportação de um ZIP único, pgvector/Ollama portáteis, seeds e testes. É o roteiro recomendado para um workspace já isolado que recebe o pacote completo.

### Workspace: início rápido após extrair o ZIP

Na raiz extraída do projeto, com os artefatos em runtime/:

```bash
export GB_LAB="$HOME/guildbox-workspace-lab"
bash scripts/offline/workspace.sh doctor
```

Leia o **PARECER FINAL**: código de saída 0 = OK (avisos não bloqueiam);
código 2 = FALTA CORRIGIR (resolva as pendências antes de avançar).
O doctor confere os hashes do runtime, ferramentas, bibliotecas, extensões,
modelos, espaço, configuração e portas, mas não instala nem inicia serviços.
OK não substitui setup, migrations, inferência e testes.

Se as portas padrão estiverem ocupadas no notebook, use portas alternativas
livres (exemplo: export GB_API_PORT=8018 GB_WEB_PORT=5188 GB_OLLAMA_PORT=11440)
em todos os terminais, e repita doctor. No workspace novo, preserve os defaults.
Se já estiver preparado, use up ou health em vez de repetir setup.

Somente após o parecer OK, na primeira instalação:

```bash
bash scripts/offline/workspace.sh setup && bash scripts/offline/workspace.sh up
```

Mantenha up aberto (supervisor foreground). Em outro terminal, na mesma raiz,
com o mesmo GB_LAB:

```bash
export GB_LAB="$HOME/guildbox-workspace-lab"
bash scripts/offline/workspace.sh seed-demo
bash scripts/offline/workspace.sh simulate
bash scripts/offline/workspace.sh test-pipeline regressao
```

Frontend: http://127.0.0.1:5173 · Swagger: http://127.0.0.1:8000/docs.
Login sintético: demo@example.com / GuildBoxDemo!2026.
O seed usa serviços existentes, cria empresa, canal lógico, funcionário,
base e embeddings locais. Simulate chama o Playground real via API,
mostrando respostas, fontes, warnings e latência, sem enviar mensagens.
Para repetir depois de alterações, Ctrl-C no up, up novamente (migrations),
seed-demo somente se necessário restaurar os dados fictícios; repita simulate
e os testes do guia. O banco de testes é independente. Não use Docker no
workspace. Para apenas conversar com o Ollama portátil, veja a seção 6 do guia.

### Debug — IA pelo terminal

Com o workspace ligado e os seeds aplicados, execute na raiz do projeto.
Em um terminal novo, use o mesmo GB_LAB e as mesmas portas do up.
No workspace remoto, os padrões são 8000 (API), 5173 (web), 11434 (Ollama).
No laboratório local com portas alternativas:

```bash
export GB_LAB="$HOME/guildbox-upload-lab"
export GB_API_PORT=8018 GB_WEB_PORT=5188 GB_OLLAMA_PORT=11440
```

**1. Conversa livre com o modelo (sem planner):**

```bash
bash scripts/offline/workspace.sh chat
```

Digite mensagens no prompt interativo. Use /set verbose para medir tempos e
tokens/s, /show parameters para consultar parâmetros, /clear para limpar
o contexto e /bye para sair. Esse comando usa o Ollama do LAB, sem levantar
outro servidor. Não consulta o conhecimento da empresa.

**2. Testar apenas o planner com uma pergunta específica:**

```bash
bash scripts/offline/workspace.sh planner "Qual o preço do corte clássico?"
```

O planner classifica a intenção, usando o contexto da Sofia Demo, o modelo
e o schema reais do GuildBox. Mostra timeout, tamanho do prompt, rota,
confiança, saída bruta e latência. Não executa o RAG nem a resposta final.
Código 0 = decisão válida; 1 = fallback. Não é uma nota de acurácia.

**3. Investigar planner, recuperação e contexto preparado:**

```bash
bash scripts/offline/workspace.sh debug "Qual o preço do corte clássico?"
````

Exibe a decisão, fontes recuperadas, catálogo e contexto; não gera a
resposta final nem envia mensagem. O diagnóstico consulta conhecimento
também para fins de inspeção, portanto não replica a ordem exata do Playground.

**4. Testar a mesma pergunta pelo Playground real (via API):**

```bash
bash scripts/offline/workspace.sh simulate --question "Qual o preço do corte clássico?"
```

Mostra resposta final, fontes, avisos e tempo. O Playground é efêmero: não
mantém histórico de conversa nem cria reservas. Execute cada teste por vez.

**Timeout e logs.** Para acompanhar a inferência:
```bash
tail -f "$GB_LAB/logs/ollama.log"
```

O limite do planner está em backend/app/core/config.py
(agent_router_timeout_seconds, Field com le=30.0), e o valor do LAB
em "$GB_LAB/offline.env" (AGENT_ROUTER_TIMEOUT_SECONDS=30).
Para experimentar 120 segundos, altere apenas em uma cópia de teste
o limite le para 120.0 e a configuração do LAB para 120. Reinicie up
com Ctrl-C no supervisor e o mesmo GB_LAB/portas. Não repita setup/seed.
Registre o valor original e restaure após o diagnóstico; aumentar o prazo
não melhora a velocidade nem altera as metas de desempenho. O timeout
geral OLLAMA_TIMEOUT_SECONDS é independente do limite do planner.

Há três modalidades: laboratório nativo manual para acesso pelo navegador do
host, laboratório nativo com isolamento de rede e Docker. O modo Docker de
avaliação é independente do Compose histórico. Nenhuma exige Ollama Cloud.

### Início rápido — avaliação reproduzível com Make

O código, os testes, os seeds e os comandos estão no repositório. Use sempre
um checkout limpo para avaliação. A preparação externa de binários, imagens,
caches e pesos é necessária; não confunda código clonado com ambiente instalado.

```bash
git clone --branch feat/refactor-0002-0009 https://github.com/cirotorres/guildbox.git
cd guildbox
make doctor
make help
```

Se Make não estiver instalado, execute `bash scripts/offline/doctor.sh`.
Veja [avaliação com ou sem modelos reais](docs/OFFLINE.md#8-avaliação-do-sistema-quando-a-máquina-remota-é-desconhecida)
para decidir quais testes são possíveis e como rodar contratos sem Ollama.

Use uma revisão que já contenha estes arquivos (o clone só inclui commits
publicados). Se o repositório for entregue como snapshot, basta entrar na raiz.

**Docker, para desenvolvimento em máquina com Docker Compose v2+ e acesso
aos artefatos de instalação:**

```bash
make init
make install
make up
make health
```

`install` baixa imagens e instala as dependências nas imagens da aplicação.
`up` cria PostgreSQL/pgvector, banco de teste, Redis, Ollama, migrations,
API, worker e frontend no projeto Compose independente `guildbox-eval`.
Na primeira subida, os modelos locais são baixados se ausentes; isso exige
conectividade ou provisionamento prévio. Não precisa de Ollama Cloud.
Endereços locais: frontend http://localhost:5173, API http://localhost:8000,
Swagger http://localhost:8000/docs, Ollama http://127.0.0.1:11438 e PostgreSQL
127.0.0.1:55488. Os bancos são `guildbox` e `guildbox_test`.
Não reutiliza o PostgreSQL histórico `guildbox-pg-dev`.
`make down` preserva volumes; `make up` reconstrói imagens após mudanças no
código. Evite `down -v`. Portas ajustáveis via docker/.env.eval.local.

**Linux nativo, sem Docker (necessário quando o workspace não oferece Docker):**

```bash
export GB_LAB="$HOME/guildbox-offline-lab"
make doctor
# Fase conectada e separada; omita se os artefatos já foram fornecidos.
make prepare MODE=offline
# Provisione também os binários do SO e pesos locais; consulte o guia.
make init MODE=offline
make install MODE=offline
make up MODE=offline
make health MODE=offline
```

Execute em máquina/VM dedicada e respeite a ressalva de lifecycle R2 da seção 1.
`install` é de primeira partida; na retomada use `up` (reaplica migrations
idempotentes). Sem internet desde
o início, não execute `prepare`: use wheelhouse, cache npm e modelos
previamente disponibilizados. Veja [preparação do sistema](docs/OFFLINE.md#7-preparação-de-uma-máquina-nova).
Docker é opcional, não é pré-requisito da modalidade offline.

**Ciclo de avaliação (repita antes e depois de cada implementação):**

```bash
make health
make test-fast
make test
make test-frontend
make smoke
make eval ARGS="--id social_001"
# Avaliação completa do roteador real:
make -s eval ARGS="--json" > resultado.json
```

Use `MODE=offline` em cada comando se estiver no laboratório nativo.
`test` usa exclusivamente o banco descartável de teste; `eval` usa
inferência real e pode retornar erro de meta não atingida. Não altere
casos/metas para obter PASS. `make eval-fake` verifica o harness, não a
qualidade do modelo. `make test-integration`, `make eval-tools`,
`make status` e `make logs` também estão disponíveis.
Cadastre uma conta demo e execute `make seed EMAIL=demo@example.com`
e `make index EMAIL=demo@example.com`, adicionando MODE=offline se necessário.
Veja detalhes e limites nas seções abaixo.

### Escolha da modalidade

| Modalidade | Ativação | Frontend |
|---|---|---|
| Nativo manual já preparado | [Partida e retomada (systemd --user)](docs/OFFLINE.md#6-lab-manual-no-host) | `http://127.0.0.1:5187` |
| Nativo isolado | `scripts/offline/guildbox-offline.sh` (seção 1) | `http://localhost:5173`, dentro do namespace |
| Docker avaliação (novo, independente) | `make init` / `make up` | `http://localhost:5173` |
| Docker histórico | `make local-init` / `make local-up` (seção 2) | `http://localhost:5173` |

O modo manual usa o perfil offline da aplicação e serviços locais, sem exigir
Docker; não bloqueia a rede do sistema operacional. Foi utilizado no LAB R1
com os seis serviços e indexação real de 27 itens da base demo. O modo isolado
é o adequado para comprovar execução sem internet. Não misture bancos, portas,
configurações ou comandos de encerramento entre as modalidades.

### 1. Linux nativo, offline e CPU

A execução do stack nativo foi demonstrada em Linux x86_64, com rede externa
indisponível, sem GPU e sem Docker. A implementação está integrada à branch
de desenvolvimento; a revisão de segurança do bootstrap e a homologação
integral pós-R1 ainda estão em andamento. Qualidade do modelo local e agenda
conversacional são funcionalidades em desenvolvimento.

**Leia o [guia offline](docs/OFFLINE.md) antes de executar.** Use um checkout
limpo e um laboratório descartável, em uma máquina/VM dedicada. Até concluir
a revisão do gerenciamento de processos (R2), não use o bootstrap para
iniciar/encerrar serviços em um host compartilhado nem reutilize PID files
de laboratórios anteriores.

Pré-requisitos provisionados antes de desligar a rede:

| Componente | Requisito |
|---|---|
| Sistema | Linux x86_64; glibc 2.39 testada; namespaces de rede permitidos |
| Python | 3.12 ou compatível com as wheels preparadas; venv/pip |
| Node/npm | Node 20.19+ na série 20, 22.12+ na série 22 ou posterior; npm |
| Banco | PostgreSQL 16 + extensões vector, pg_trgm e btree_gist |
| Fila | Redis 7 ou compatível |
| IA | Ollama 0.18.2 testado; modelos locais llama3.2:3b e embeddinggemma (768 dimensões) |
| Ferramentas | Bash, util-linux (unshare/nsenter), iproute2, curl e utilitários PostgreSQL/Redis; Chromium/Chrome para E2E |
| Artefatos | wheelhouse, cache npm e pesos dos modelos previamente disponíveis |

Os modelos de referência ocupam cerca de 2,6 GB em disco e cerca de 3,6 GB de
RAM juntos durante inferência no teste anterior, além dos demais serviços.
Não há garantia de desempenho idêntico em outra máquina.

**Preparação conectada (somente se os artefatos ainda não estiverem disponíveis):**

A partir da raiz de um checkout limpo, em ambiente dedicado:

```bash
export GB_LAB="$HOME/guildbox-offline-lab"
S=scripts/offline/guildbox-offline.sh
"$S" prepare
```

Isso prepara as dependências Python fixadas e o cache npm. Instale previamente
os binários de sistema e provisione os manifests e blobs dos modelos no
diretório `$GB_LAB/ollama-models` (ou informe `GB_OLLAMA_MODELS` com um
store dedicado). Não basta ter o nome do modelo listado: os pesos precisam
estar presentes localmente. Verifique integridade, arquitetura e licenças.
Veja [provisionamento e caminhos](docs/OFFLINE.md#3-bootstrap-nativo-d07).
Não use `prepare` durante a fase offline. Em workspace sem internet desde o
início, todos esses artefatos devem ser disponibilizados por meio autorizado.

**Execução offline (roteiro do bootstrap; sujeito à ressalva de segurança acima):**

```bash
export GB_LAB="$HOME/guildbox-offline-lab"
S=scripts/offline/guildbox-offline.sh
"$S" check
"$S" netns-up
"$S" install
"$S" init
"$S" start
"$S" health
```

`install` exige venv nova e ausência de `frontend/node_modules`.
`init` cria um PostgreSQL descartável, bases distintas de desenvolvimento e
teste e um arquivo `offline.env` sintético a partir de
[backend/.env.offline.example](backend/.env.offline.example).
`start` inicializa PostgreSQL, Redis, Ollama, API, worker e frontend.
Não use `make local-up` para esta modalidade: ele utiliza Docker.

| Serviço | Endereço dentro do namespace |
|---|---|
| Frontend | http://localhost:5173 |
| API | http://127.0.0.1:8000 |
| Swagger | http://127.0.0.1:8000/docs |
| Ollama | http://127.0.0.1:11434 |

Esses endereços não são publicados no host/LAN. O navegador e os clientes
de teste precisam acessar o mesmo namespace; veja o E2E no guia offline.
Cadastre uma conta sintética, configure um Agent e uma Base de Conhecimento,
indexe conteúdo fictício e experimente o Playground. Não conecte canais reais.
Para consultar status e encerrar, somente no laboratório dedicado e após
verificar que os processos pertencem a ele:

```bash
"$S" status
"$S" health
"$S" stop
"$S" netns-down
```

Na retomada, `install` e `init` não precisam ser repetidos se o laboratório
já estiver provisionado, íntegro e com schema atualizado. Use `check`,
`netns-up`, `start` e `health` respeitando a ressalva de segurança.

**Limites:** instalação de pacotes do sistema em um Linux distinto ainda não
foi demonstrada; não se promete operação sem artefatos previamente disponíveis.
Instagram e e-mail reais dependem de internet; o perfil offline usa canal
simulado/desabilitado e e-mail em console. O modelo CPU de referência não
atingiu as metas históricas de precisão/latência e a agenda conversacional
ainda precisa de homologação. O perfil offline não substitui isolamento real
de rede.

### 2. Desenvolvimento com Docker (opcional)

Para o ambiente tradicional, consulte [Desenvolvimento](docs/DEVELOPMENT.md).
Os comandos `make local-init` e `make local-up` pressupõem infraestrutura
Docker preparada, incluindo o container PostgreSQL existente. Configure
`backend/.env` a partir do exemplo, sem versionar segredos. O Ollama pode
ser local ou remoto, conforme as URLs/modelos configurados; configure
o endereço alcançável pelo container, não o loopback do host.

```bash
make local-init
# Configure backend/.env e docker/.env antes de subir.
make local-up
make local-ps
make local-logs
# Encerramento (preserva volumes):
make local-down
```

### 3. LAB manual já preparado — ativação, status e encerramento

Para um laboratório provisionado com `src/`, `venv/`, `offline.env`,
pesos locais e build do frontend, consulte a sequência
completa de [partida e retomada](docs/OFFLINE.md#6-lab-manual-no-host).
O launcher e o pipeline estão no repositório (`scripts/offline/`); somente
os dados, a configuração sintética gerada, a venv e os artefatos ficam no LAB.

Comandos para verificar o LAB manual R1 (não iniciam serviços):

```bash
systemctl --user list-units 'guildbox-manual-r1-*' --all
curl --noproxy '*' -fsS http://127.0.0.1:8017/health
curl --noproxy '*' -fsS http://127.0.0.1:11437/api/tags
journalctl --user -u guildbox-manual-r1-api -n 50 --no-pager
journalctl --user -u guildbox-manual-r1-worker -n 50 --no-pager
```

Abra http://127.0.0.1:5187 depois que a API e o frontend responderem.
Swagger: http://127.0.0.1:8017/docs. Os endereços são apenas loopback.
Após confirmar que as seis unidades pertencem ao seu LAB, encerre somente elas:

```bash
systemctl --user stop guildbox-manual-r1-web guildbox-manual-r1-worker \
  guildbox-manual-r1-api guildbox-manual-r1-ollama \
  guildbox-manual-r1-redis guildbox-manual-r1-pg
```

O banco e os modelos são preservados. As unidades são transitórias: após
reiniciar o computador, use a sequência de retomada do guia, não `restart`
de uma unidade que já não existe.

### Dados de demonstração e primeiro teste

1. Cadastre uma conta fictícia pelo frontend (`/cadastro` ou link de cadastro).
   Use um endereço aceito pelo validador, por exemplo `demo@example.com`,
   e defina uma senha própria. Não use domínio `.test`; não envie mensagens
   reais. A conta não é criada pelo seed.
2. Crie um canal Instagram lógico em **Canais**, sem conectar o Instagram real.
   Crie um funcionário virtual com agendamentos habilitados, se desejar testar
   a agenda. O seed associa a base aos funcionários já existentes; se criar
   depois, confirme a associação manualmente.
3. Execute os dois comandos abaixo, substituindo o e-mail pelo da conta
   existente no banco **descartável** que pretende popular.

**LAB nativo isolado, a partir da raiz do repositório:**

```bash
export GB_LAB="$HOME/guildbox-offline-lab"
S=scripts/offline/guildbox-offline.sh
DEMO_EMAIL=demo@example.com
"$S" run python scripts/seed_barbershop_knowledge_demo.py --email "$DEMO_EMAIL"
"$S" run python scripts/index_structured_knowledge.py --email "$DEMO_EMAIL" \
  --base "Barbearia Vintage Demo"
```

**LAB manual já provisionado:**

```bash
export GB_LAB="$HOME/guildbox-manual-lab"
export GB_TEST_MODE=host
export GB_SOURCE_ROOT="$GB_LAB/src"
DEMO_EMAIL=demo@example.com
bash scripts/offline/test-pipeline.sh seed "$DEMO_EMAIL"
bash scripts/offline/test-pipeline.sh index "$DEMO_EMAIL"
```

**Docker tradicional (apenas em banco demo):**

```bash
DEMO_EMAIL=demo@example.com
docker compose --env-file docker/.env -f docker/docker-compose.yml exec -T \
  -e PYTHONPATH=/app api python /app/scripts/seed_barbershop_knowledge_demo.py \
  --email "$DEMO_EMAIL"
docker compose --env-file docker/.env -f docker/docker-compose.yml exec -T \
  -e PYTHONPATH=/app api python /app/scripts/index_structured_knowledge.py \
  --email "$DEMO_EMAIL" --base "Barbearia Vintage Demo"
```

Os alvos Make de seed existentes fixam um e-mail histórico, não o usuário
recém-criado. Prefira os comandos explícitos acima para outra conta.

O seed oficial é idempotente e carrega perfil fictício, 10 FAQs, 3 políticas,
6 serviços, 4 produtos e 2 profissionais com agenda básica. Não cria
usuário, canal, funcionário ou reserva. A indexação real depende do Ollama
ativo; aguarde o status atualizado da base antes de testar o RAG.

Abra **Funcionários Virtuais → Playground** e experimente:

| Pergunta | Evidência esperada |
|---|---|
| Quanto custa o corte clássico? | R$ 45,00 |
| Quanto tempo demora o degradê navalhado? | 60 minutos |
| Vocês aceitam Pix? | Sim |
| Tem estacionamento? | Duas vagas rotativas e convênio |
| Quanto custa a pomada Matte Vintage? | R$ 49,90 |
| Vocês fazem tatuagem? | Não inventar informação; fallback seguro |

Verifique o conteúdo e a latência; o modelo local pode demorar mais na
primeira chamada. Para a agenda, consulte os profissionais e serviços em
**Agendamentos**. Não trate uma resposta textual do Playground como
comprovação de uma reserva persistida.

### Pipeline de testes pelo terminal (versionável no repositório)

A partir da raiz de um checkout limpo, após preparar e ativar o LAB
nativo isolado conforme a seção 1 e respeitar o gate de lifecycle:

```bash
export GB_LAB="$HOME/guildbox-offline-lab"
bash scripts/offline/test-pipeline.sh help
bash scripts/offline/test-pipeline.sh health
bash scripts/offline/test-pipeline.sh regressao
bash scripts/offline/test-pipeline.sh fake
bash scripts/offline/test-pipeline.sh smoke
bash scripts/offline/test-pipeline.sh planner --id social_001
```

| Comando | Avaliação |
|---|---|
| `regressao` | contratos dos provedores, segurança e grounding |
| `no-db` | testes marcados no_db (alguns requerem PG) |
| `integracao` | vetores, retrieval e runtime |
| `completo` | suíte backend no banco exclusivo de testes |
| `frontend` | lint, testes e build |
| `fake` | harness de avaliação com oráculo, sem IA real |
| `smoke` | chat e embedding real do Ollama |
| `planner` / `tools` | avaliação real dos 87 casos versionados |
| `debug EMAIL "pergunta"` | diagnóstico de uma mensagem e fontes |
| `seed EMAIL` / `index EMAIL` | dados demo e embeddings da base |

Exporte `GB_TEST_MODE=host` e `GB_SOURCE_ROOT` apontando para o checkout
limpo/snapshot do LAB se estiver usando a modalidade manual. Nesse modo,
`frontend` exige `GB_FRONTEND_API_URL` com a URL do backend incluindo
`/api/v1`. O teste de saúde do modo host verifica banco, Redis, Ollama e
frontend; verifique API e worker também no supervisor do LAB.
Os scripts não iniciam serviços; no modo isolado usam o runner existente.
Não execute pytest contra um banco real: o wrapper valida os nomes
`guildbox` e `guildbox_test` e o socket privado do LAB antes dos testes
que limpam tabelas. O checkout usado para testes não pode ter backend/.env.

Para comparar uma alteração, salve o resultado antes e depois, mantendo
o mesmo modelo, configuração, casos e condições de hardware:

```bash
bash scripts/offline/test-pipeline.sh planner --json > baseline.json
# Aplique a alteração e repita em ambiente equivalente.
bash scripts/offline/test-pipeline.sh planner --json > depois.json
diff -u baseline.json depois.json
```

O avaliador retorna código 1 quando as metas não são atingidas; não confunda
isso com falha de infraestrutura. Não execute benchmarks concorrentes.
Não é necessário abrir navegador para estes testes. Para jornadas com
persistência de agenda, use testes de integração e o E2E documentado
em [OFFLINE.md](docs/OFFLINE.md), não apenas o Playground.

### Configuração e testes

O [guia offline](docs/OFFLINE.md#1-configuração-por-função-d01d02) descreve as
quatro factories, credenciais e identidade dos índices. Para Ollama local,
selecione explicitamente `AI_PROVIDER=ollama` e as demais funções conforme
o exemplo offline; não use chave Cloud em endpoints locais.
Para APIs externas, selecione `openai_compatible`, URL/modelo/chave do
provedor por função e capacidades suportadas. A validação do adaptador foi
por testes de contrato, não por uma API externa real.

A troca de modelo/endpoint/revisão de embeddings pode exigir reindexação;
nunca reutilize vetores legados sem confirmar compatibilidade. O guia de
desenvolvimento documenta testes, lint e build. Use sempre um banco de
teste separado e descartável.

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
| [Desenvolvimento](docs/DEVELOPMENT.md) | ambiente tradicional, portas, comandos e testes |
| [Offline nativo e provedores de IA](docs/OFFLINE.md) | instalação sem Docker/internet, CPU, configuração por função, limites e reindexação |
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

## Distribuição offline

Consulte [o guia de instalação offline](docs/GUIA-WORKSPACE.md). Os pesos dos modelos são fornecidos separadamente. O código próprio é MIT; componentes de terceiros mantêm suas licenças originais.
