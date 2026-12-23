#!/usr/bin/env bash
# Dedicated offline workspace, foreground services only; no PID-file lifecycle.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
export GB_LAB="${GB_LAB:-$HOME/guildbox-workspace-lab}"
LAB="$GB_LAB"
RUNTIME="${GB_RUNTIME:-$ROOT/runtime}"
PG="${GB_PGBIN:-$RUNTIME/postgresql/usr/lib/postgresql/16/bin}"
OLLAMA="${GB_OLLAMA_BIN:-$RUNTIME/ollama/bin/ollama}"
MODELS="${GB_OLLAMA_MODELS:-$RUNTIME/models}"
WHEELS="${GB_WHEELHOUSE:-$RUNTIME/prep/wheelhouse}"
CACHE="${GB_NPM_CACHE:-$RUNTIME/prep/npm-cache}"
MANIFEST="${GB_WHEELHOUSE_SHA256:-$RUNTIME/prep/wheelhouse.sha256}"
PY="$LAB/venv/bin/python"
RUN="$ROOT/scripts/offline/run_native.py"
API_PORT="${GB_API_PORT:-8000}"
WEB_PORT="${GB_WEB_PORT:-5173}"
OLLAMA_PORT="${GB_OLLAMA_PORT:-11434}"
export GB_TEST_MODE=host GB_SOURCE_ROOT="$ROOT" GB_FRONTEND_API_URL="http://127.0.0.1:$API_PORT/api/v1"
export GB_API_PORT="$API_PORT" GB_WEB_PORT="$WEB_PORT" GB_OLLAMA_PORT="$OLLAMA_PORT"
for port in "$API_PORT" "$WEB_PORT" "$OLLAMA_PORT"; do
  [[ "$port" =~ ^[1-9][0-9]{3,4}$ ]] && (( port >= 1024 && port <= 65535 )) || exit 2
done
[[ "$API_PORT" != "$WEB_PORT" && "$API_PORT" != "$OLLAMA_PORT" && "$WEB_PORT" != "$OLLAMA_PORT" ]] || exit 2
die() { echo "ERRO: $*" >&2; exit 2; }
gb() { "$PY" "$RUN" --lab "$LAB" --source "$ROOT" -- "$@"; }
# The shipped template uses private Unix sockets and the default PG port.
# Never reuse a real .env, database or existing service directory.
safe_lab() {
  [[ "$LAB" = /* && "$LAB" != *[[:space:]]* ]] || die 'GB_LAB must be absolute and without spaces'
  [[ ! -e "$ROOT/backend/.env" && ! -e "$ROOT/frontend/.env" && ! -e "$ROOT/frontend/.env.local" ]] || die 'use a clean upload without real .env files'
  [[ "$LAB" != "$ROOT" && "$LAB" != / && "$LAB" != "$HOME" ]] || die 'use a dedicated LAB directory'
}
pg_ready() { "$PG/pg_isready" -h "$LAB/pgsock" -p 5432 -U guildbox; }
case "${1:-help}" in
help)
  cat <<'HELP'
workspace.sh doctor | verify | prepare | prepare-mirror | init | migrate | health
workspace.sh setup | up | seed-demo | simulate [--question "text"]
workspace.sh chat | planner "question" | debug "question"
workspace.sh serve pg|redis|ollama|api|worker|web
workspace.sh test-pipeline COMMAND [args]
First use: verify, prepare (or prepare-mirror), init; run each service in its own terminal.
No system packages installed. No background processes or PID-based kill.
Only for a dedicated workspace; host profile is not OS network isolation.
HELP
  ;;
doctor)
  # A missing Python 3.12 is itself a prerequisite failure; use Python 3
  # for the diagnostic if possible, without installing anything.
  if ! command -v python3 >/dev/null && ! command -v python3.12 >/dev/null; then
    echo 'FALTA CORRIGIR: Python 3.12 (nenhum Python 3 disponível para o diagnóstico).'
    exit 2
  fi
  diagnostic_python="$(command -v python3.12 || command -v python3)"
  GB_RUNTIME="$RUNTIME" GB_PGBIN="$PG" GB_OLLAMA_BIN="$OLLAMA" GB_OLLAMA_MODELS="$MODELS" GB_WHEELHOUSE="$WHEELS" GB_NPM_CACHE="$CACHE" GB_WHEELHOUSE_SHA256="$MANIFEST" "$diagnostic_python" -B "$ROOT/scripts/offline/workspace-doctor.py"
  ;;
verify)
  safe_lab
  for cmd in python3.12 node npm redis-server redis-cli curl; do command -v "$cmd" >/dev/null || die "missing $cmd"; done
  [[ -x "$PG/postgres" && -x "$PG/initdb" && -x "$OLLAMA" ]] || die 'missing PostgreSQL/Ollama binaries'
  share="$("$PG/pg_config" --sharedir)"
  for ext in vector pg_trgm btree_gist; do [[ -f "$share/extension/$ext.control" ]] || die "missing $ext"; done
  for bin in "$PG/postgres" "$PG/initdb" "$PG/psql" "$OLLAMA"; do
    if ldd "$bin" 2>&1 | grep -q 'not found'; then die "missing shared library: $bin (inspect ldd)"; fi
  done
  for model in llama3.2/3b embeddinggemma/latest; do [[ -f "$MODELS/manifests/registry.ollama.ai/library/$model" ]] || die "missing $model"; done
  "$PG/postgres" --version
  echo 'Runtime presence OK. Check model hashes and wheelhouse separately.'
  ;;
prepare|prepare-mirror)
  safe_lab
  umask 077
  mkdir -p "$LAB"/{home,logs,storage,pgsock,redis,ollama-home}
  chmod 700 "$LAB" "$LAB/pgsock" "$LAB/redis"
  [[ ! -e "$LAB/venv" && ! -e "$ROOT/frontend/node_modules" ]] || die 'first install requires fresh venv and node_modules'
  python3.12 -m venv "$LAB/venv"
  if [[ "$1" == prepare ]]; then
    (cd "$WHEELS" && sha256sum --quiet -c "$MANIFEST")
    "$PY" -m pip install --no-index --find-links "$WHEELS" -r "$ROOT/backend/requirements-offline.lock.txt" -r "$ROOT/backend/build-requirements-offline.lock.txt"
    mkdir -p "$LAB/npm-cache"
    cp -a "$CACHE/_cacache" "$LAB/npm-cache/"
    (cd "$ROOT/frontend" && npm ci --offline --cache "$LAB/npm-cache" --no-audit --no-fund)
  else
    # Use only the workspace's authorized package mirror/configuration.
    "$PY" -m pip install -r "$ROOT/backend/requirements-offline.lock.txt" -r "$ROOT/backend/build-requirements-offline.lock.txt"
    (cd "$ROOT/frontend" && npm ci --no-audit --no-fund)
  fi
  "$PY" -m pip check
  (cd "$ROOT/frontend" && VITE_API_URL="$GB_FRONTEND_API_URL" npm run build)
  ;;
init)
  safe_lab
  umask 077
  mkdir -p "$LAB"/{home,logs,storage,pgsock,redis,ollama-home}
  chmod 700 "$LAB" "$LAB/pgsock" "$LAB/redis"
  [[ -x "$PY" ]] || die 'run prepare first'
  if [[ ! -e "$LAB/offline.env" ]]; then
    python3.12 - "$ROOT" "$LAB" "$MODELS" "$API_PORT" "$WEB_PORT" "$OLLAMA_PORT" <<'PYCODE'
import hashlib, pathlib, secrets, sys
root, lab, models = map(pathlib.Path, sys.argv[1:4])
api_port, web_port, ollama_port = sys.argv[4:]
text = (root/"backend/.env.offline.example").read_text()
manifest = models/"manifests/registry.ollama.ai/library/embeddinggemma/latest"
revision = hashlib.sha256(manifest.read_bytes()).hexdigest()
text = text.replace("@LAB@", str(lab)).replace("@JWT@", secrets.token_hex(32)).replace("@WEBHOOK@", secrets.token_hex(24))
text = text.replace("EMBEDDING_SPACE_REVISION=\n", f"EMBEDDING_SPACE_REVISION={revision}\n")
text = text.replace("localhost:5173", f"localhost:{web_port}").replace("127.0.0.1:5173", f"127.0.0.1:{web_port}")
text = text.replace("127.0.0.1:11434", f"127.0.0.1:{ollama_port}")
path = lab/"offline.env"
with path.open("x") as f: f.write(text)
path.chmod(0o600)
PYCODE
  fi
  [[ -f "$LAB/pgdata/PG_VERSION" ]] || "$PG/initdb" -D "$LAB/pgdata" -U guildbox -A trust -E UTF8 --locale=C.UTF-8
  echo 'Start pg in its own terminal, then run migrate.'
  ;;
migrate)
  safe_lab
  pg_ready
  for db in guildbox guildbox_test; do
    "$PG/psql" -h "$LAB/pgsock" -p 5432 -U guildbox -d postgres -Atc "select 1 from pg_database where datname='$db'" | grep -qx 1 || "$PG/createdb" -h "$LAB/pgsock" -p 5432 -U guildbox "$db"
  done
  gb -m alembic upgrade head
  gb -c 'import os; from alembic import command; from alembic.config import Config; os.environ["DATABASE_URL"]=os.environ["DATABASE_URL_TEST"]; command.upgrade(Config("alembic.ini"),"head")'
  ;;
serve)
  safe_lab
  [[ -f "$LAB/offline.env" ]] || die 'run init first'
  case "${2:-}" in
    pg) exec "$PG/postgres" -D "$LAB/pgdata" -h '' -k "$LAB/pgsock" -p 5432 -c unix_socket_permissions=0700 -c jit=off ;;
    redis) exec redis-server --port 0 --unixsocket "$LAB/redis/redis.sock" --unixsocketperm 700 --save '' --appendonly no --dir "$LAB/redis" --daemonize no ;;
    ollama) exec env -i PATH=/usr/bin:/bin HOME="$LAB/ollama-home" OLLAMA_HOST="127.0.0.1:$OLLAMA_PORT" OLLAMA_MODELS="$MODELS" OLLAMA_NO_CLOUD=1 OLLAMA_NOPRUNE=1 OLLAMA_NUM_PARALLEL=1 OLLAMA_MAX_LOADED_MODELS=2 CUDA_VISIBLE_DEVICES=-1 HIP_VISIBLE_DEVICES=-1 ROCR_VISIBLE_DEVICES=-1 "$OLLAMA" serve ;;
    api) gb -m uvicorn app.main:app --host 127.0.0.1 --port "$API_PORT" ;;
    worker) gb -m dramatiq app.workers.tasks --processes 1 --threads 2 ;;
    web) cd "$ROOT/frontend"; export VITE_API_URL="$GB_FRONTEND_API_URL"; exec ./node_modules/.bin/vite --host 127.0.0.1 --port "$WEB_PORT" --strictPort ;;
    *) die 'choose pg|redis|ollama|api|worker|web' ;;
  esac
  ;;
health)
  pg_ready
  redis-cli -s "$LAB/redis/redis.sock" ping
  curl --noproxy '*' -fsS "http://127.0.0.1:$OLLAMA_PORT/api/tags"; echo
  curl --noproxy '*' -fsS "http://127.0.0.1:$API_PORT/health"; echo
  curl --noproxy '*' -fsS -o /dev/null -w 'Frontend HTTP %{http_code}\n' "http://127.0.0.1:$WEB_PORT/"
  echo 'Confirm worker ready in its terminal.'
  ;;
setup)
  safe_lab
  bash "$ROOT/scripts/offline/workspace.sh" verify
  bash "$ROOT/scripts/offline/workspace.sh" prepare
  bash "$ROOT/scripts/offline/workspace.sh" init
  ;;
up)
  safe_lab
  exec python3.12 "$ROOT/scripts/offline/workspace-up.py"
  ;;
seed-demo)
  safe_lab
  gb scripts/seed_workspace_demo.py --lab "$LAB"
  ;;
chat)
  safe_lab
  [[ -x "$PY" && -f "$LAB/offline.env" ]] || die 'LAB not provisioned; confira GB_LAB'
  # The offline runner loads the selected LAB configuration, not shell credentials.
  url="$(gb -c 'from app.core.config import get_settings; print(get_settings().ollama_base_url)')"
  [[ "$url" == "http://127.0.0.1:$OLLAMA_PORT" ]] || die 'Porta diferente do LAB; confira GB_OLLAMA_PORT'
  GB_OLLAMA_PORT="$OLLAMA_PORT" exec bash "$ROOT/scripts/offline/ollama-demo.sh" chat
  ;;
planner)
  safe_lab
  [[ $# == 2 ]] || die 'Uso: workspace.sh planner "pergunta"'
  [[ -x "$PY" && -f "$LAB/offline.env" ]] || die 'LAB not provisioned; confira GB_LAB'
  gb scripts/debug_workspace_planner.py --lab "$LAB" -- "$2"
  ;;
debug)
  safe_lab
  [[ $# == 2 ]] || die 'Uso: workspace.sh debug "pergunta"'
  [[ -x "$PY" && -f "$LAB/offline.env" ]] || die 'LAB not provisioned; confira GB_LAB'
  exec bash "$ROOT/scripts/offline/test-pipeline.sh" debug demo@example.com "$2"
  ;;
simulate)
  shift
  exec python3.12 "$ROOT/scripts/offline/workspace-demo.py" --port "$API_PORT" "$@"
  ;;
test-pipeline) shift; exec bash "$ROOT/scripts/offline/test-pipeline.sh" "$@" ;;
*) die 'see help' ;;
esac
