#!/usr/bin/env bash
# GuildBox — bootstrap nativo offline, sem Docker e sem privilégios (spec 0010).
#
# Fases:
#   prepare      (CONECTADA, separada) wheelhouse + cache npm a partir dos locks.
#   netns-up     cria namespace de rede sem egress (só loopback) via unshare.
#   check        valida pré-requisitos; falha listando o que falta.
#   install      venv nova (pip --no-index) e npm ci --offline, dentro do netns.
#   init         cluster PG16 descartável, bases, offline.env sintético, migrations.
#   start        PG, Redis, Ollama, API (uvicorn), worker (dramatiq), frontend (vite preview).
#   health       readiness de todos os serviços; código != 0 se algo falhar.
#   status|stop|netns-down|shell|run CMD...
#
# Variáveis: GB_LAB (obrigatória: diretório do laboratório, fora do repositório),
# GB_WHEELHOUSE, GB_NPM_CACHE, GB_OLLAMA_MODELS (default: dentro de GB_LAB/prep).
# Todos os serviços escutam apenas em 127.0.0.1/sockets Unix do netns do lab.
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SELF="$REPO/scripts/offline/guildbox-offline.sh"
: "${GB_LAB:?defina GB_LAB com o diretório do laboratório}"
LAB="$(mkdir -p "$GB_LAB" && cd "$GB_LAB" && pwd)"
WHEELHOUSE="${GB_WHEELHOUSE:-$LAB/prep/wheelhouse}"
NPM_CACHE="${GB_NPM_CACHE:-$LAB/prep/npm-cache}"
OLLAMA_MODELS_DIR="${GB_OLLAMA_MODELS:-$LAB/ollama-models}"
WHEELHOUSE_SHA256="${GB_WHEELHOUSE_SHA256:-$LAB/prep/wheelhouse.sha256}"
PGBIN="${GB_PGBIN:-/usr/lib/postgresql/16/bin}"
PYTHON="${GB_PYTHON:-python3.12}"
NODE_BIN_DIR="${GB_NODE_BIN_DIR:-$(dirname "$(command -v node 2>/dev/null || echo /usr/bin/node)")}"
OLLAMA_BIN="${GB_OLLAMA_BIN:-$(command -v ollama 2>/dev/null || echo /usr/local/bin/ollama)}"
REQUIRED_MODELS="${GB_REQUIRED_MODELS:-llama3.2:3b embeddinggemma:latest}"
API_PORT=8000
WEB_PORT=5173
OLLAMA_ADDR=127.0.0.1:11434
RUN="$LAB/run"
LOGS="$LAB/logs"
HOLDER_PID_FILE="$RUN/netns-holder.pid"
SAFE_PATH="$LAB/venv/bin:$NODE_BIN_DIR:/usr/local/bin:/usr/bin:/bin"

log() { printf '[guildbox-offline] %s\n' "$*" >&2; }
die() { log "ERRO: $*"; exit 1; }

holder_alive() { [[ -f "$HOLDER_PID_FILE" ]] && kill -0 "$(cat "$HOLDER_PID_FILE")" 2>/dev/null; }

# Reexecuta o próprio script dentro do netns quando necessário.
in_netns() {
  if [[ "${GB_IN_NETNS:-}" == "1" ]]; then return 0; fi
  holder_alive || die "netns inexistente; rode: $0 netns-up"
  exec nsenter --preserve-credentials -U -n -t "$(cat "$HOLDER_PID_FILE")" --wd="$PWD" \
    env GB_IN_NETNS=1 GB_LAB="$LAB" GB_WHEELHOUSE="$WHEELHOUSE" GB_NPM_CACHE="$NPM_CACHE" \
    GB_OLLAMA_MODELS="$OLLAMA_MODELS_DIR" GB_WHEELHOUSE_SHA256="$WHEELHOUSE_SHA256" GB_PGBIN="$PGBIN" GB_PYTHON="$PYTHON" \
    GB_NODE_BIN_DIR="$NODE_BIN_DIR" GB_OLLAMA_BIN="$OLLAMA_BIN" GB_REBUILD_WEB="${GB_REBUILD_WEB:-1}" \
    PATH="$SAFE_PATH" \
    "$SELF" "$@"
}

# Ambiente sanitizado: só variáveis do offline.env (sem herdar proxies/segredos do host).
app_env() {
  [[ -f "$LAB/offline.env" ]] || die "falta $LAB/offline.env; rode: $0 init"
  # `exec`: o PID registrado é o do próprio serviço (sem wrapper órfão no stop).
  exec env -i PATH="$SAFE_PATH" HOME="$LAB/home" LANG=C.UTF-8 PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH="$REPO/backend" bash -c 'set -a; . "$1"; set +a; shift; exec "$@"' _ "$LAB/offline.env" "$@"
}

assert_no_egress() {
  if getent hosts pypi.org >/dev/null 2>&1; then die "DNS externo resolve: netns não isolado"; fi
  if timeout 3 bash -c 'exec 3<>/dev/tcp/1.1.1.1/443' 2>/dev/null; then die "egress TCP aberto"; fi
  local routes; routes="$(ip route 2>/dev/null || true)"
  [[ -z "$routes" ]] || die "há rotas além de loopback: $routes"
}

cmd_prepare() {  # Fase conectada: nunca roda no netns.
  [[ "${GB_IN_NETNS:-}" != "1" ]] || die "prepare é a fase conectada; rode fora do netns"
  mkdir -p "$LAB/prep"
  "$PYTHON" -m venv "$LAB/prep/dl-venv"
  "$LAB/prep/dl-venv/bin/python" -m pip download --only-binary=:all: --no-deps -d "$WHEELHOUSE" \
    -r "$REPO/backend/requirements-offline.lock.txt" -r "$REPO/backend/build-requirements-offline.lock.txt"
  (cd "$WHEELHOUSE" && sha256sum ./*.whl) > "$WHEELHOUSE_SHA256"
  local fill="$LAB/prep/npm-fill"; rm -rf "$fill"; mkdir -p "$fill"
  cp "$REPO/frontend/package.json" "$REPO/frontend/package-lock.json" "$fill/"
  (cd "$fill" && npm ci --cache "$NPM_CACHE" --no-audit --no-fund --ignore-scripts && rm -rf node_modules)
  log "prepare concluído; modelos Ollama devem ser copiados para $OLLAMA_MODELS_DIR (ver docs)"
}

cmd_netns_up() {
  mkdir -p "$RUN" "$LOGS"
  if holder_alive; then log "netns já ativo (holder $(cat "$HOLDER_PID_FILE"))"; return 0; fi
  nohup unshare -U -n --map-user="$(id -u)" --map-group="$(id -g)" --keep-caps \
    sh -c 'ip link set lo up && echo $$ > "$1" && exec sleep infinity' _ "$HOLDER_PID_FILE" \
    > "$LOGS/netns-holder.log" 2>&1 &
  for _ in $(seq 50); do holder_alive && break; sleep 0.1; done
  holder_alive || die "unshare falhou (veja $LOGS/netns-holder.log); sem isolamento não há prova offline"
  GB_IN_NETNS=1 nsenter --preserve-credentials -U -n -t "$(cat "$HOLDER_PID_FILE")" \
    bash -c "$(declare -f die log assert_no_egress); assert_no_egress"
  log "netns ativo: holder $(cat "$HOLDER_PID_FILE"), somente loopback"
}

cmd_netns_down() {
  holder_alive || { log "netns inativo"; return 0; }
  kill "$(cat "$HOLDER_PID_FILE")"; rm -f "$HOLDER_PID_FILE"; log "netns encerrado"
}

cmd_check() {
  local missing=()
  command -v "$PYTHON" >/dev/null || missing+=("python ($PYTHON)")
  "$PYTHON" -c 'import sys; sys.exit(sys.version_info < (3, 12))' 2>/dev/null || missing+=("python>=3.12")
  [[ -x "$NODE_BIN_DIR/node" ]] || missing+=("node")
  if [[ -x "$NODE_BIN_DIR/node" ]] && ! "$NODE_BIN_DIR/node" -e '
    const [a,b]=process.versions.node.split(".").map(Number);
    process.exit((a===20&&b>=19)||(a===22&&b>=12)||a>22?0:1)'; then missing+=("node ^20.19 || >=22.12"); fi
  [[ -x "$NODE_BIN_DIR/npm" ]] || missing+=("npm")
  for bin in initdb pg_ctl postgres pg_isready createdb psql; do
    [[ -x "$PGBIN/$bin" ]] || missing+=("postgresql16:$bin")
  done
  local share; share="$("$PGBIN/pg_config" --sharedir 2>/dev/null || echo /usr/share/postgresql/16)"
  for ext in vector pg_trgm btree_gist; do
    [[ -f "$share/extension/$ext.control" ]] || missing+=("extensão PG $ext")
  done
  command -v redis-server >/dev/null || missing+=("redis-server")
  [[ -x "$OLLAMA_BIN" ]] || missing+=("ollama")
  command -v unshare >/dev/null && command -v nsenter >/dev/null || missing+=("util-linux unshare/nsenter")
  [[ -d "$WHEELHOUSE" ]] && compgen -G "$WHEELHOUSE/*.whl" >/dev/null || missing+=("wheelhouse em $WHEELHOUSE")
  if [[ -f "$WHEELHOUSE_SHA256" && -d "$WHEELHOUSE" ]]; then
    (cd "$WHEELHOUSE" && sha256sum --quiet -c "$WHEELHOUSE_SHA256") >/dev/null 2>&1 \
      || missing+=("wheelhouse íntegro (sha256)")
  fi
  [[ -d "$NPM_CACHE/_cacache" ]] || missing+=("cache npm em $NPM_CACHE")
  for model in $REQUIRED_MODELS; do
    local name="${model%%:*}" tag="${model#*:}"
    [[ -f "$OLLAMA_MODELS_DIR/manifests/registry.ollama.ai/library/$name/$tag" ]] \
      || missing+=("modelo Ollama $model em $OLLAMA_MODELS_DIR")
  done
  if ((${#missing[@]})); then
    printf 'FALTANDO: %s\n' "${missing[@]}" >&2
    return 1
  fi
  log "check OK"
}

cmd_install() {
  in_netns install "$@"
  assert_no_egress
  [[ ! -e "$LAB/venv" ]] || die "$LAB/venv já existe; remova para uma instalação limpa"
  env -i PATH=/usr/bin:/bin HOME="$LAB/home" PIP_NO_CACHE_DIR=1 "$PYTHON" -m venv "$LAB/venv"
  env -i PATH=/usr/bin:/bin HOME="$LAB/home" PIP_NO_CACHE_DIR=1 "$LAB/venv/bin/python" -m pip install \
    --no-index --find-links "$WHEELHOUSE" \
    -r "$REPO/backend/requirements-offline.lock.txt" -r "$REPO/backend/build-requirements-offline.lock.txt"
  "$LAB/venv/bin/python" -m pip check
  [[ ! -e "$REPO/frontend/node_modules" ]] || die "frontend/node_modules já existe; remova para npm ci limpo"
  (cd "$REPO/frontend" && env -i PATH="$SAFE_PATH" HOME="$LAB/home" \
    npm ci --offline --cache "$NPM_CACHE" --no-audit --no-fund)
  log "install OK (venv $LAB/venv, node_modules via cache $NPM_CACHE)"
}

cmd_init() {
  in_netns init "$@"
  mkdir -p "$RUN" "$LOGS" "$LAB/home" "$LAB/storage" "$LAB/ollama-home"
  install -d -m 700 "$LAB/pgsock" "$LAB/redis"
  if [[ ! -f "$LAB/offline.env" ]]; then
    local jwt hook
    jwt="$(head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n')"
    hook="$(head -c 24 /dev/urandom | od -An -tx1 | tr -d ' \n')"
    sed -e "s#@LAB@#$LAB#g" -e "s#@JWT@#$jwt#" -e "s#@WEBHOOK@#$hook#" \
      "$REPO/backend/.env.offline.example" > "$LAB/offline.env"
    chmod 600 "$LAB/offline.env"
  fi
  if [[ ! -f "$LAB/pgdata/PG_VERSION" ]]; then
    "$PGBIN/initdb" -D "$LAB/pgdata" -U guildbox -A trust -E UTF8 --locale=C.UTF-8 > "$LOGS/initdb.log"
  fi
  start_pg
  for db in guildbox guildbox_test; do
    "$PGBIN/psql" -h "$LAB/pgsock" -U guildbox -d postgres -Atc \
      "select 1 from pg_database where datname='$db'" | grep -q 1 \
      || "$PGBIN/createdb" -h "$LAB/pgsock" -U guildbox "$db"
  done
  (cd "$REPO/backend" && app_env python -m alembic upgrade head)
  (cd "$REPO/backend" && app_env bash -c 'DATABASE_URL="$DATABASE_URL_TEST" python -m alembic upgrade head')
  (cd "$REPO/backend" && app_env python -m alembic check)
  log "init OK"
}

start_pg() {
  "$PGBIN/pg_ctl" -D "$LAB/pgdata" status >/dev/null 2>&1 && return 0
  "$PGBIN/pg_ctl" -D "$LAB/pgdata" -l "$LOGS/postgres.log" -w start \
    -o "-c listen_addresses=127.0.0.1 -p 5432 -k $LAB/pgsock -c unix_socket_permissions=0700"
}

start_bg() {  # nome comando... (registra PID; não duplica)
  local name="$1"; shift
  if [[ -f "$RUN/$name.pid" ]] && kill -0 "$(cat "$RUN/$name.pid")" 2>/dev/null; then return 0; fi
  # Grupo de processos próprio: `stop` encerra o serviço e todos os filhos.
  nohup setsid "$@" > "$LOGS/$name.log" 2>&1 &
  echo $! > "$RUN/$name.pid"
}

wait_http() {  # url segundos
  for _ in $(seq "$2"); do curl -fsS -o /dev/null "$1" 2>/dev/null && return 0; sleep 1; done
  return 1
}

cmd_start() {
  in_netns start "$@"
  assert_no_egress
  start_pg
  if ! redis-cli -s "$LAB/redis/redis.sock" ping >/dev/null 2>&1; then
    redis-server --bind 127.0.0.1 --port 6379 --unixsocket "$LAB/redis/redis.sock" --unixsocketperm 700 \
      --save '' --appendonly no --dir "$LAB/redis" --daemonize yes --pidfile "$RUN/redis.pid" \
      --logfile "$LOGS/redis.log"
  fi
  start_bg ollama env -i PATH=/usr/bin:/bin HOME="$LAB/ollama-home" OLLAMA_HOST="$OLLAMA_ADDR" \
    OLLAMA_MODELS="$OLLAMA_MODELS_DIR" OLLAMA_NOPRUNE=1 OLLAMA_NO_CLOUD=1 OLLAMA_KEEP_ALIVE=30m \
    OLLAMA_NUM_PARALLEL=1 OLLAMA_MAX_LOADED_MODELS=2 CUDA_VISIBLE_DEVICES= HIP_VISIBLE_DEVICES= \
    "$OLLAMA_BIN" serve
  wait_http "http://$OLLAMA_ADDR/api/tags" 30 || die "Ollama não respondeu"
  cd "$REPO/backend"
  # `run` reexecuta este script (já no netns) com o ambiente sanitizado do offline.env.
  start_bg api "$SELF" run python -m uvicorn app.main:app --host 127.0.0.1 --port "$API_PORT"
  start_bg worker "$SELF" run python -m dramatiq app.workers.tasks --processes 1 --threads 2
  cd "$REPO/frontend"
  if [[ ! -f dist/index.html || "${GB_REBUILD_WEB:-1}" == "1" ]]; then
    env -i PATH="$SAFE_PATH" HOME="$LAB/home" VITE_API_URL="http://localhost:$API_PORT/api/v1" \
      npm run build > "$LOGS/web-build.log" 2>&1 || die "build do frontend falhou ($LOGS/web-build.log)"
  fi
  start_bg web env -i PATH="$SAFE_PATH" HOME="$LAB/home" \
    "$REPO/frontend/node_modules/.bin/vite" preview --host 127.0.0.1 --port "$WEB_PORT" --strictPort
  wait_http "http://127.0.0.1:$API_PORT/health" 60 || die "API não respondeu (veja $LOGS/api.log)"
  wait_http "http://127.0.0.1:$WEB_PORT/" 30 || die "frontend não respondeu (veja $LOGS/web.log)"
  log "start OK — API http://127.0.0.1:$API_PORT  Web http://localhost:$WEB_PORT (somente no netns)"
}

cmd_health() {
  in_netns health "$@"
  local failed=0
  check() { if eval "$2" >/dev/null 2>&1; then echo "PASS $1"; else echo "FAIL $1"; failed=1; fi; }
  check "isolamento (sem DNS/rota externa)" assert_no_egress
  check "postgres pg_isready" "'$PGBIN/pg_isready' -h '$LAB/pgsock' -U guildbox -d guildbox"
  check "postgres extensões vector/pg_trgm/btree_gist" \
    "[ \"\$('$PGBIN/psql' -h '$LAB/pgsock' -U guildbox -d guildbox -Atc \"select count(*) from pg_extension where extname in ('vector','pg_trgm','btree_gist')\")\" = 3 ]"
  check "redis PING" "[ \"\$(redis-cli -s '$LAB/redis/redis.sock' ping)\" = PONG ]"
  for model in $REQUIRED_MODELS; do
    check "ollama modelo local $model" \
      "curl -fsS http://$OLLAMA_ADDR/api/tags | grep -q '\"name\":\"$model\"'"
  done
  check "ollama somente CPU (log)" "grep -q 'inference compute.*library=cpu' '$LOGS/ollama.log'"
  check "api /health" "curl -fsS http://127.0.0.1:$API_PORT/health | grep -q ok"
  check "porta da API pertence ao PID registrado" \
    "ss -ltnpH 'sport = :$API_PORT' | grep -q \"pid=\$(cat '$RUN/api.pid'),\""
  # Readiness do banco pela API: login inexistente exige consulta e responde 401.
  check "api consulta o banco (login inválido = 401)" \
    "[ \"\$(curl -s -o /dev/null -w '%{http_code}' -X POST http://127.0.0.1:$API_PORT/api/v1/auth/login -d 'username=nobody@example.invalid&password=x')\" = 401 ]"
  check "worker dramatiq vivo" "kill -0 \$(cat '$RUN/worker.pid')"
  check "frontend servido" "curl -fsS http://127.0.0.1:$WEB_PORT/ | grep -qi '<div id=\"root\"'"
  return "$failed"
}

cmd_status() {
  for f in "$RUN"/*.pid; do
    [[ -e "$f" ]] || continue
    local pid; pid="$(cat "$f")"
    if kill -0 "$pid" 2>/dev/null; then echo "UP   $(basename "$f" .pid) pid=$pid"; else echo "DOWN $(basename "$f" .pid)"; fi
  done
}

cmd_stop() {
  in_netns stop "$@"
  for name in web worker api ollama; do
    if [[ -f "$RUN/$name.pid" ]]; then
      local pid; pid="$(cat "$RUN/$name.pid")"
      kill -- "-$pid" 2>/dev/null || kill "$pid" 2>/dev/null || true
      for _ in $(seq 50); do kill -0 "$pid" 2>/dev/null || break; sleep 0.2; done
      rm -f "$RUN/$name.pid"
    fi
  done
  redis-cli -s "$LAB/redis/redis.sock" shutdown nosave >/dev/null 2>&1 || true
  rm -f "$RUN/redis.pid"
  "$PGBIN/pg_ctl" -D "$LAB/pgdata" -m fast stop >/dev/null 2>&1 || true
  log "serviços do lab encerrados (netns permanece; use netns-down)"
}

cmd_run() { in_netns run "$@"; cd "$REPO/backend"; app_env "$@"; }
cmd_shell() { in_netns shell; cd "$REPO/backend"; app_env bash -i; }

case "${1:-}" in
  prepare) shift; cmd_prepare "$@" ;;
  netns-up) shift; cmd_netns_up ;;
  netns-down) shift; cmd_netns_down ;;
  check) shift; cmd_check ;;
  install) shift; cmd_install "$@" ;;
  init) shift; cmd_init "$@" ;;
  start) shift; cmd_start "$@" ;;
  health) shift; cmd_health "$@" ;;
  status) shift; cmd_status ;;
  stop) shift; cmd_stop "$@" ;;
  run) shift; cmd_run "$@" ;;
  shell) shift; cmd_shell ;;
  *) sed -n '2,20p' "$0"; exit 2 ;;
esac
