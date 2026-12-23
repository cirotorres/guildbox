# GuildBox — guia de preparação e avaliação em workspace Linux offline

Guia operacional para uso humano, a partir de um pacote local do projeto.
Data de referência: 10/12/2026. Não é um roteiro de mensagens para o assistente
de programação. Escreva suas próprias mensagens e respeite as regras do ambiente.

## Roteiro principal — ZIP único

Na máquina local, preparar e revisar a pasta runtime/ e gerar **um** arquivo
`guildbox-offline.zip` conforme a seção 3. Depois de extrair no workspace,
entre na pasta guildbox (no diretório escolhido), e execute:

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

O up mantém os seis serviços sob um supervisor em primeiro plano. Aguarde
"GuildBox ready". Em outro terminal, entre na mesma raiz:

```bash
export GB_LAB="$HOME/guildbox-workspace-lab"
bash scripts/offline/workspace.sh seed-demo
bash scripts/offline/workspace.sh simulate
bash scripts/offline/workspace.sh test-pipeline regressao
```

Acesse http://127.0.0.1:5173. Login **demo@example.com** e senha sintética
**GuildBoxDemo!2026**. O seed cria a conta, canal lógico, Sofia Demo, base de
conhecimento, catálogo, agenda básica e índice real, sem canal externo.
O simulate executa três perguntas reais no Playground via API, com resposta,
fontes, warnings e latência. Não pontua automaticamente nem cria reservas.
Para rodar uma pergunta específica:
```bash
bash scripts/offline/workspace.sh simulate --question "Qual o preço do corte clássico?"
```

Após implementar, encerre o supervisor com Ctrl-C, execute up novamente
(migrations nas duas bases), repita as mesmas simulações e testes. Preserve
os dados; não repita setup se já instalado. Não reexecute seed-demo
desnecessariamente, pois repõe os dados de referência. Os comandos manuais
das seções seguintes são alternativas de diagnóstico caso o fluxo principal
falhe. Não é preciso executar as duas modalidades.

## Índice

1. [Ambiente e limites](#1-ambiente-e-limites)
2. [O que levar e o que excluir](#2-o-que-levar-e-o-que-excluir)
3. [Preparar o pacote no notebook](#3-preparar-o-pacote-no-notebook)
4. [Primeiros comandos no workspace](#4-primeiros-comandos-no-workspace)
5. [PostgreSQL e pgvector](#5-postgresql-e-pgvector)
6. [Ollama e modelos](#6-ollama-e-modelos)
7. [Instalação e inicialização](#7-instalação-e-inicialização)
8. [Conta de teste e dados fictícios](#8-conta-de-teste-e-dados-fictícios)
9. [Avaliação inicial](#9-avaliação-inicial)
10. [Avaliação durante e depois da implementação](#10-avaliação-durante-e-depois-da-implementação)
11. [Contingência sem banco ou modelos](#11-contingência-sem-banco-ou-modelos)
12. [Encerramento e retomada](#12-encerramento-e-retomada)
13. [Mapa de arquivos](#13-mapa-de-arquivos)
14. [Checklist e estado de validação](#14-checklist-e-estado-de-validação)

## 1. Ambiente e limites

Ambiente Linux de referência: 4 CPUs, 16 GB de RAM, Python 3.12, Node 22/npm, Git e ferramentas de compilação. A execução nativa não exige Docker, GPU ou acesso externo à rede. Verifique espaço livre, arquitetura, glibc, disponibilidade de Redis e permissões locais.

O assistente que modifica o código não é o modelo interno do GuildBox.
O GuildBox usa Ollama local para chat, planner, agenda e embedding.
A avaliação de qualidade da IA só existe quando há inferência real.
O perfil offline da aplicação restringe destinos, mas não cria isolamento
de rede do SO. O roteiro deste guia usa processos foreground em um workspace
dedicado que já não possui internet; não usa o bootstrap antigo de PID files.

Use dados sintéticos e não inclua credenciais reais nos pacotes de distribuição.

## 2. O que levar e o que excluir

Código, migrations, testes, fixtures sintéticas, locks, scripts e documentação
do projeto. A pasta opcional runtime/ contém artefatos locais de terceiros:

| Caminho | Conteúdo |
|---|---|
| runtime/ollama/ | Ollama 0.18.2 e bibliotecas CPU |
| runtime/models/ | Manifests e blobs do Llama 3.2 3B e EmbeddingGemma |
| runtime/postgresql/ | PostgreSQL 16.16 privado com pgvector 0.8.4 |
| runtime/prep/wheelhouse/ | Wheels Python para Linux x86_64 / Python 3.12 |
| runtime/prep/npm-cache/ | Cache npm |
| runtime/licenses/ | Licenças e avisos dos componentes |
| runtime/SHA256SUMS | Integridade dos arquivos |
| runtime/PROVENANCE.md | Origem, versões e limites |
| vendor/pgvector/ | Código-fonte original pgvector 0.8.4 e licença |

Os modelos juntos ocupam 2.64 GB decimais. O Ollama CPU foi reduzido para
aproximadamente 46 MiB, a cópia PostgreSQL para aproximadamente 49 MiB e os
caches para aproximadamente 72 MiB. O runtime inteiro ocupa cerca de 2.7 GiB
no disco local. A lista completa conferida com manifesto totalizou cerca de
2,81 GB de arquivos regulares antes da compactação. O exportador permite
gerar um ZIP local candidato; confirmar licenças e limite antes do upload.

NÃO incluir: .git (histórico/config), .env reais, chaves e tokens, venvs,
node_modules, bancos de dados, uploads de clientes, storage, logs de execução,
caches pessoais e dados de outras empresas. Revisar também segredos escritos
diretamente no código, arquivos de exemplos, fixtures e metadados. A filtragem
do empacotador não substitui auditoria humana de conteúdo.

runtime/ está dentro da árvore local do repositório, mas ignorado no Git.
Não enviar modelos/binários ao GitHub. Antes de compartilhar, confirmar
limite de upload, possibilidade de incluir artefatos de terceiros, licenças
e avisos de redistribuição. Não aceitar uma exceção de verificação de arquivos
para dados reais. Se os modelos não puderem ser compartilhados, usar pacote
de código e a contingência da seção 11.

## 3. Preparar o pacote no notebook

Execute na raiz do checkout que contém esta versão. Não é necessário publicar
no GitHub para produzir o pacote: o exportador usa arquivos rastreados atuais
e arquivos novos não ignorados. Revisar o diff e a lista antes de empacotar.

```bash
git status --short
git diff --check
python3 scripts/offline/package-workspace.py --list
```

Integridade do runtime candidato:

```bash
(cd runtime && sha256sum --quiet -c SHA256SUMS)
python3 scripts/offline/package-workspace.py --include-runtime --list
```

Pacote somente de código:

```bash
python3 scripts/offline/package-workspace.py \
  --output "$HOME/Downloads/guildbox-source.tar.gz"
```

Pacote completo único, para envio após revisão das licenças e confirmação
do limite de upload. ZIP materializa os links relativos das bibliotecas
Ollama como cópias regulares e guarda modos Unix; o formato tar.gz
também é suportado. O destino deve ser fora do repositório e não existir:

```bash
python3 scripts/offline/package-workspace.py --include-runtime \
  --output "$HOME/Downloads/guildbox-offline.zip"
unzip -t "$HOME/Downloads/guildbox-offline.zip"
sha256sum "$HOME/Downloads/guildbox-offline.zip"
```

Se o extrator remoto não preservar modos executáveis, confirme o manifesto
e restaure apenas os executáveis conhecidos (chmod u+x no binário Ollama
e nos arquivos de runtime/postgresql/usr/lib/postgresql/16/bin/).

Não enviar automaticamente. Conferir o arquivo e seu conteúdo antes do upload.
Se houver mudanças no código, gerar novo pacote com nome diferente. Se houver
alteração em runtime/, rever origem, licenças e regenerar seu manifesto após
a revisão; não trocar hashes para esconder falhas de integridade.

## 4. Primeiros comandos no workspace

Extraia o pacote em um diretório de sua escolha. Sem internet, não dependa de git clone ou downloads.

Entre na raiz do GuildBox. Execute:

```bash
pwd
ls -la
bash scripts/offline/doctor.sh
export GB_LAB="$HOME/guildbox-workspace-lab"
bash scripts/offline/workspace.sh doctor
uname -m
getconf GNU_LIBC_VERSION
command -v pg_config
command -v make
command -v tmux
```

Se Make não existir, todos os comandos Bash deste guia funcionam sem ele.
Se os artefatos completos estiverem presentes, valide:

```bash
(cd runtime && sha256sum --quiet -c SHA256SUMS)
bash scripts/offline/workspace.sh verify
```

Se houver incompatibilidade de arquitetura ou bibliotecas dinâmicas ausentes,
não forçar binários. Usar ferramentas nativas disponíveis e as contingências.
Não alterar configurações de segurança da máquina nem buscar acesso externo.

## 5. PostgreSQL e pgvector

A biblioteca pgvector via pip e a extensão vector do PostgreSQL são coisas
diferentes. O pip NÃO instala a extensão no servidor. Verifique a instalação
nativa, se existir pg_config:

```bash
pg_config --version
pg_config --bindir
pg_config --sharedir
pg_config --pkglibdir
test -f "$(pg_config --sharedir)/extension/vector.control" && echo "vector disponível"
test -f "$(pg_config --includedir-server)/postgres.h" && echo "headers disponíveis"
test -f "$(pg_config --pgxs)" && echo "PGXS disponível"
```

### A — extensão disponível

Se a versão do servidor for compatível, é possível escolher o binário nativo
antes de inicializar o laboratório:

```bash
export GB_PGBIN="$(pg_config --bindir)"
bash scripts/offline/workspace.sh verify
```

Depois de iniciar o banco privado (seção 7), confirmar disponibilidade com
SQL na base descartável. As migrations do GuildBox criam as extensões.

```bash
"$GB_PGBIN/psql" -h "$GB_LAB/pgsock" -U guildbox -d guildbox -c \
  "SELECT name, default_version, installed_version FROM pg_available_extensions WHERE name IN ('vector','pg_trgm','btree_gist');"
```

### B — compilar código-fonte sem internet

O arquivo vendor/pgvector/pgvector-0.8.4.tar.gz contém fonte e licença
oficiais. Use somente se houver Make, compilador, headers e PGXS da versão
exata do servidor. Compilar em pasta temporária:

```bash
PG_CONFIG="$(command -v pg_config)"
test -f "$("$PG_CONFIG" --includedir-server)/postgres.h"
test -f "$("$PG_CONFIG" --pgxs)"
BUILD_DIR="$(mktemp -d /tmp/guildbox-pgvector.XXXXXX)"
tar -xzf vendor/pgvector/pgvector-0.8.4.tar.gz -C "$BUILD_DIR"
make -C "$BUILD_DIR/pgvector-0.8.4" PG_CONFIG="$PG_CONFIG" OPTFLAGS="" with_llvm=no
```

Compilar sozinho não ativa a extensão. Só executar make install em uma
instalação própria do PostgreSQL, ou com autorização explícita e permissões
para modificar a instalação alvo. DESTDIR prepara uma árvore de distribuição,
não torna a extensão automaticamente visível ao PostgreSQL nativo.
Não usar sudo/apt-get no workspace, não sobrescrever extensão do sistema,
não copiar .so de outro major. Se faltar header ou permissão, usar opção C.

### C — PostgreSQL privado preparado

É o caminho padrão deste roteiro: runtime/postgresql/usr/lib/postgresql/16/bin.
Não precisa instalar pgvector no sistema. A cópia local contém vector 0.8.4,
pg_trgm e btree_gist; a carga e operação vetorial já foram verificadas no Ubuntu
local. Ainda depende das bibliotecas do SO e de compatibilidade x86_64/glibc.

```bash
unset GB_PGBIN
PG="$PWD/runtime/postgresql/usr/lib/postgresql/16/bin"
"$PG/pg_config" --version --sharedir --pkglibdir
ldd "$PG/postgres"
ldd "$("$PG/pg_config" --pkglibdir)/vector.so"
bash scripts/offline/workspace.sh verify
```

Se ldd mostrar not found, não é portátil nesse SO. Não instalar bibliotecas
aleatórias nem misturar versões do servidor. Solicitar suporte ou avaliar
somente as partes que não dependem do banco. Nunca iniciar dois majors
diferentes no mesmo pgdata. Não importar banco real.

## 6. Ollama e modelos

**Distribuição reduzida:** os pesos de Llama 3.2 3B e EmbeddingGemma não acompanham este pacote. Providencie os blobs e manifests originais antes de executar inferência ou testes reais. O manifesto SHA256SUMS verifica somente os artefatos incluídos nesta distribuição.

A cópia CPU está em runtime/ollama/bin/ollama e runtime/ollama/lib/ollama/.
Os pesos estão em runtime/models/{blobs,manifests}. O binário não contém
os pesos; não basta instalar um pacote Python ollama. Não usar ollama pull
no workspace sem internet. Os modelos devem ser provisionados separadamente em runtime/models ou em um servidor compatível acessível localmente.

```bash
runtime/ollama/bin/ollama --version
ldd runtime/ollama/bin/ollama
ls runtime/models/manifests/registry.ollama.ai/library
```

Modelos de referência:
- Llama 3.2 3B Q4_K_M, 2.019.393.189 bytes, chat/planner/agenda.
- EmbeddingGemma, 621.875.917 bytes, 768 dimensões.

O launcher inicia Ollama em 127.0.0.1:11434 com HOME e store próprios,
cloud desativado e configuração CPU. A revisão do embedding é derivada
do hash do manifest no init. Se trocar os pesos, rever a revisão,
reindexar e preservar comparabilidade da avaliação. Não use credenciais
reais, endpoints externos, ou o modelo do assistente de programação como
API do sistema sem autorização específica.

### Diagnóstico independente do Ollama

Abra um terminal na raiz. Este teste não exige Python do projeto, banco,
Redis ou frontend. Usa Python 3 do sistema para a chamada HTTP e o embedding.

```bash
bash scripts/offline/ollama-demo.sh serve
```

Em outro terminal na raiz:

```bash
bash scripts/offline/ollama-demo.sh status
bash scripts/offline/ollama-demo.sh chat
# /bye termina apenas a conversa
bash scripts/offline/ollama-demo.sh ask "Olá, você está pronto?"
bash scripts/offline/ollama-demo.sh embed
bash scripts/offline/ollama-demo.sh ps
```

Porta padrão 11439, endpoint http://127.0.0.1:11439. Ajuste
GB_OLLAMA_PORT em ambos os terminais se estiver ocupada. Ctrl-C no serve
para desligar. A instância principal do workspace usa 11434 por padrão.
O teste de diagnóstico é opcional; não mantenha duas inferências carregadas
durante benchmarks em máquina com 16 GB de RAM.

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

## 7. Instalação e inicialização

Execute em checkout limpo sem backend/.env real. Os dados são gerados
fora do código em GB_LAB e podem ser preservados ao retomar.
Primeira instalação (artefatos completos):

```bash
export GB_LAB="$HOME/guildbox-workspace-lab"
bash scripts/offline/workspace.sh verify
bash scripts/offline/workspace.sh prepare
bash scripts/offline/workspace.sh init
```

prepare cria venv, instala wheels com pip --no-index, executa npm ci --offline
com cache privado, pip check e build. init gera configuração sintética e
cluster PostgreSQL. Não repetir prepare em venv/node_modules já existentes.
Se não houver wheels/cache e o mirror autorizado oferecer as versões, usar
prepare-mirror em laboratório novo; nunca alterar locks sem registrar a
diferença. A instalação via mirror pode falhar em versões ausentes.

**Inicialização foreground:** abra terminais diferentes no desktop (ou tmux).
Em todos entre na mesma raiz e defina o mesmo GB_LAB e, se houver, GB_PGBIN.
O terminal do PostgreSQL:

```bash
export GB_LAB="$HOME/guildbox-workspace-lab"
bash scripts/offline/workspace.sh serve pg
```

Em outro terminal, depois que o PostgreSQL aceitar conexões:

```bash
export GB_LAB="$HOME/guildbox-workspace-lab"
bash scripts/offline/workspace.sh migrate
```

Cria guildbox e guildbox_test separadamente e aplica migrations aos dois.
Depois abra um terminal para CADA serviço (mesma raiz e GB_LAB).
Execute uma linha por terminal, não todas em sequência no mesmo shell:

```bash
bash scripts/offline/workspace.sh serve redis
bash scripts/offline/workspace.sh serve ollama
bash scripts/offline/workspace.sh serve api
bash scripts/offline/workspace.sh serve worker
bash scripts/offline/workspace.sh serve web
```

O Redis usa socket privado, a fila não é persistente. O backend e frontend
só escutam em loopback. Não usar portas de terceiros, nem iniciar duas vezes
o mesmo serviço. Antes de API/worker, aguardar Redis PONG e Ollama /api/tags.
Depois verificar:

```bash
bash scripts/offline/workspace.sh health
```

| Serviço | Endereço no navegador do desktop |
|---|---|
| Frontend | http://127.0.0.1:5173 |
| Backend health | http://127.0.0.1:8000/health |
| Swagger | http://127.0.0.1:8000/docs |
| Ollama | http://127.0.0.1:11434/api/tags |
| PostgreSQL | socket Unix GB_LAB/pgsock |
| Redis | socket Unix GB_LAB/redis/redis.sock |

Com Make disponível, os equivalentes são make workspace-verify,
make workspace-prepare, make workspace-init, make workspace-migrate,
make workspace-serve SERVICE=pg (ou redis, ollama, api, worker, web) e
make workspace-health. Exportar GB_LAB antes. Não usar make up default:
ele seleciona Docker. O roteiro foreground não depende de systemd ou sudo.
Para cada rodada de código, reinicie API e worker com Ctrl-C e o comando
serve correspondente, aplique migrations se houver alterações de schema e
reconstrua dependências somente quando necessário.

## 8. Conta de teste e dados fictícios

No navegador do desktop, abra /cadastro e crie uma empresa fictícia
Barbearia Vintage Demo com e-mail demo@example.com e senha sintética
definida apenas para aquele laboratório. Não use domínio .test, senha
pessoal ou conta real. Em Canais, crie um canal lógico sem conexão ao
Instagram real. Em Funcionários Virtuais, crie um funcionário de demonstração.

Aplique os seeds oficiais e indexe a base, substituindo o e-mail pelo usado:

```bash
bash scripts/offline/workspace.sh test-pipeline seed demo@example.com
bash scripts/offline/workspace.sh test-pipeline index demo@example.com
```

O seed cria perfil, políticas, FAQs, serviços, produtos e agenda básica; não
cria usuário ou funcionário. Associe a base Barbearia Vintage Demo ao
funcionário, se não estiver associada. Confirme status da indexação na UI.
O seed de referência produziu 27 itens indexados em um laboratório anterior.
Não conecte canal real, não envie mensagens reais.

## 9. Avaliação inicial

Antes de qualquer nova funcionalidade, registre versão/configuração,
hardware, modelos e conjunto de testes. Se a entrega não tiver .git,
use o manifesto do pacote/revisão informado e mantenha cópia local de
resultados somente dentro do workspace. Execute um lote por vez, sem
benchmark concorrente, e registre o exit code real.

```bash
bash scripts/offline/workspace.sh health
bash scripts/offline/workspace.sh test-pipeline regressao
bash scripts/offline/workspace.sh test-pipeline completo
bash scripts/offline/workspace.sh test-pipeline frontend
bash scripts/offline/workspace.sh test-pipeline fake
bash scripts/offline/workspace.sh test-pipeline smoke
bash scripts/offline/workspace.sh test-pipeline planner --id social_001
```

Para rodar o avaliador completo de 87 casos reais, pode levar vários minutos
ou mais em CPU (dependendo de latência e timeouts). Guardar resultados
no workspace:

```bash
mkdir -p "$GB_LAB/results"
bash scripts/offline/workspace.sh test-pipeline planner --json > "$GB_LAB/results/baseline.json"
echo "Exit code: $?"
```

O comando com --check retorna não zero se não atingir as metas; não
confundir meta falha com falha do processo de instalação. O fake é
oráculo, não mede inteligência. O smoke mede comunicação e dimensão, não
acurácia. Os testes Pytest usam guildbox_test, nunca o banco demo. Não
reduzir metas existentes.

Avaliação do RAG no Playground (funcionário associado à base):
- Preço corte clássico: R$ 45,00.
- Degradê navalhado: 60 minutos.
- Pomada Matte Vintage: R$ 49,90.
- Pix: sim.
- Estacionamento: duas vagas rotativas e convênio.
- Informação inexistente: resposta segura sem inventar.
- Agenda: verificar disponibilidade e persistência; Playground não cria
  reserva. Consultar agendamentos e dados persistidos, não apenas a frase.

Para diagnóstico do planner e fontes:

```bash
bash scripts/offline/workspace.sh test-pipeline debug demo@example.com "Qual o preço do corte clássico?"
```

Esse diagnóstico não gera a resposta final do modelo principal e não envia
mensagens pelo canal. Para E2E automatizado, consulte a seção 3 de
[OFFLINE.md](OFFLINE.md) e rode apenas em banco demo descartável com Chrome
disponível; não interpretar um texto do modelo como prova de reserva.

## 10. Avaliação durante e depois da implementação

Antes de cada alteração, escolher os testes relevantes e entender falhas
existentes. Depois da implementação, rodar o mesmo subconjunto; ao final,
repetir a bateria inicial com os mesmos modelos, configuração, dados
sintéticos e casos. Avaliar o produto e a qualidade do trabalho do agente
separadamente. Não é necessário software comparador; registrar o resultado
de cada etapa. A avaliação real do planner mede acurácia geral/por grupo,
convertidas, estado, p50/p95 e fallback. A qualidade final do atendimento
precisa de avaliação própria de fatos, fontes e abstinência.

Metas históricas da spec 0008: convertidas >=95%, estado >=90%, p95 <=2,5s,
fallback <=3%. No teste anterior do Llama 3B houve resultado abaixo dessas
metas. Não alterar métricas ou casos apenas para obter PASS. Não presumir
que os testes completos da nova versão já passaram.

## 11. Contingência sem banco ou modelos

Se Ollama/pesos ou PostgreSQL/pgvector não funcionarem no workspace, ainda
é possível avaliar contratos e regras determinísticas. A seção 8 de
[OFFLINE.md](OFFLINE.md) contém o procedimento completo para venv e
configuração sintética sem servidor ativo. Se o mirror for a única fonte
autorizada, instalar as mesmas dependências fixadas por pip a partir dele,
registrando qualquer indisponibilidade. Não inventar notas de acurácia
real nem simular inferência para apresentar resultados como reais.

Subconjunto já demonstrado sem banco/modelos: 103 testes focais e 87
casos do avaliador fake. Outros testes podem exigir banco; o marcador
no_db sozinho não garante isso. Sem modelo real, declarar a avaliação
semântica NÃO AVALIADA. Escolher funcionalidade compatível com o ambiente.

## 12. Encerramento e retomada

Finalizar testes/jobs. Em cada terminal próprio, Ctrl-C, na ordem:
frontend, worker, API, Ollama, Redis, PostgreSQL. Não usar killall,
pkill por nome ou manipular PID files de outros serviços. O banco,
venv, modelos, código e resultados ficam no workspace. O Redis deste
roteiro perde jobs ainda pendentes quando encerrado. Não apague pgdata.

Ao retomar: entrar na mesma raiz, exportar o mesmo GB_LAB, iniciar PG,
migrate (idempotente para schema atual), Redis, Ollama, API, worker, web,
health. Não repetir prepare/initdb se o cluster já existe. Não trocar
a origem/major do PostgreSQL em pgdata existente. Preserve o diretório de trabalho e os dados locais entre sessões.

## 13. Mapa de arquivos

| Caminho | Uso |
|---|---|
| scripts/offline/workspace.sh | Setup, up, seed-demo, simulate, testes |
| scripts/offline/workspace-up.py | Supervisor dos seis serviços em primeiro plano |
| scripts/offline/workspace-demo.py | Simulações via API e relatório de respostas |
| scripts/offline/ollama-demo.sh | Conversa e embeddings isolados do restante do stack |
| backend/scripts/seed_workspace_demo.py | Conta, funcionário e índice demo |
| scripts/offline/doctor.sh | Inventário genérico da máquina |
| scripts/offline/workspace-doctor.py | Parecer do workspace: OK, avisos ou pendências; invocado por workspace.sh doctor |
| scripts/offline/package-workspace.py | Exportador local, antes do upload |
| scripts/offline/test-pipeline.sh | Comandos de avaliação |
| scripts/offline/pytest_lab.py | Proteção do banco descartável |
| scripts/offline/run_native.py | Ambiente Python sintético |
| backend/.env.offline.example | Template sem segredos reais |
| backend/tests/ | Testes backend |
| frontend/src/test/ | Testes frontend (consultar scripts package.json) |
| backend/evaluations/router_cases.json | Casos versionados do planner |
| backend/scripts/evaluate_router.py | Avaliação real/fake |
| backend/scripts/seed_barbershop_knowledge_demo.py | Seed de conhecimento |
| backend/scripts/index_structured_knowledge.py | Indexação estruturada |
| scripts/offline/e2e_journey.py | Jornada E2E sintética |
| vendor/pgvector/ | Fonte original para compilação offline |
| runtime/ | Binários, modelos e caches candidatos (fora do Git) |

## 14. Checklist e estado de validação

- [x] Roteiro técnico, scripts e testes no repositório local.
- [x] Fonte pgvector 0.8.4 obtida e compilada para PG16 local.
- [x] PostgreSQL privado iniciou e executou vector 0.8.4, pg_trgm, btree_gist.
- [x] Ollama CPU privado executou chat e embeddings 768 com quatro CPUs.
- [x] Pacote somente de código extraído em diretório limpo: instalação pip/npm dos caches, build frontend, init, migrations nas duas bases, regressão focal (103 testes) e avaliador fake (87 casos).
- [x] Novo supervisor up iniciou os seis serviços em cópia limpa com portas alternativas, sem interferir no LAB original; seed-demo repetido, funcionário preservado, 27 embeddings após correção da base principal; regressão focal 103/103.
- [x] Ollama independente na porta 11439: resposta em português, embedding 768, 100% CPU.
- [x] Simulação real via login/API Playground: a pergunta sobre estacionamento retornou fallback por timeout do planner (30 s). Não é acerto de conteúdo; qualidade real continua pendente.
- [ ] Homologação conjunta com isolamento real de rede (unshare local recusou permissão de uid_map; não foi contornado).
- [ ] Confirmar autorização de upload de modelos/binários e limite de tamanho.
- [ ] Revisar licenças/avisos de terceiros e conteúdo integral antes de compartilhar.
- [ ] Confirmar compatibilidade binária com arquitetura e bibliotecas do workspace.
- [ ] Homologar todas as etapas na máquina remota efetiva.
- [ ] Consolidar/registrar checkpoint local antes do pacote definitivo.
- [ ] Avaliar baseline real dentro do workspace, conforme suas capacidades.

O ambiente local já existente não foi substituído. O bootstrap antigo de
namespace/PID files permanece com ressalvas R2; este guia não depende dele.
Nenhum pacote é enviado automaticamente. Os resultados da prova de
componentes não equivalem a uma homologação integral do workspace remoto.
