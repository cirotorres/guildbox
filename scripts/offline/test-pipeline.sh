#!/usr/bin/env bash
# Run from any directory; default is the repository's isolated offline LAB.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cmd="${1:-help}"
if [[ "$cmd" == help || "$cmd" == --help ]]; then
  cat <<'HELP'
Usage: bash scripts/offline/test-pipeline.sh COMMAND [args]
  health       service readiness
  regressao    provider contracts and grounding
  no-db        tests marked no_db (some require PostgreSQL)
  integracao   vector retrieval and runtime
  completo     full backend suite (disposable test DB only)
  frontend     lint, tests and build
  fake         router evaluator with oracle, not model quality
  smoke        real Ollama chat and embeddings
  planner      real router, supports --id, --group, --json
  tools        real tool router, supports --id, --group, --json
  debug EMAIL "question"  inspect planner and retrieval, no channel delivery
  seed EMAIL   official barbershop seed for existing demo account
  index EMAIL  generate embeddings for demo knowledge base
Set GB_LAB to the provisioned LAB directory.
Default GB_TEST_MODE=isolated uses guildbox-offline.sh run in its namespace.
GB_TEST_MODE=host is for a separately prepared host LAB, not proof of isolation.
Optional GB_SOURCE_ROOT selects a clean snapshot in host mode.
HELP
  exit 0
fi
shift
: "${GB_LAB:?set GB_LAB to the provisioned disposable LAB}"
LAB="$(cd "$GB_LAB" && pwd)"
export GB_LAB="$LAB"
MODE="${GB_TEST_MODE:-isolated}"
SOURCE="$(cd "${GB_SOURCE_ROOT:-$ROOT}" && pwd)"
[[ -f "$LAB/offline.env" && -x "$LAB/venv/bin/python" ]] || { echo 'LAB not provisioned' >&2; exit 2; }
[[ ! -e "$SOURCE/backend/.env" ]] || { echo 'Use a clean checkout without backend/.env' >&2; exit 2; }
S="$ROOT/scripts/offline/guildbox-offline.sh"
case "$MODE" in
  isolated)
    [[ "$SOURCE" == "$ROOT" ]] || { echo 'Isolated mode uses the current checkout' >&2; exit 2; }
    # Lifecycle remains governed by the existing bootstrap and its R2 gate.
    gb() { "$S" run python "$@"; }
    ;;
  host)
    gb() { "$LAB/venv/bin/python" "$ROOT/scripts/offline/run_native.py" --lab "$LAB" --source "$SOURCE" -- "$@"; }
    ;;
  *) echo 'Invalid GB_TEST_MODE' >&2; exit 2 ;;
esac
tests() { gb "$ROOT/scripts/offline/pytest_lab.py" "$LAB" -q -p no:cacheprovider "$@"; }
case "$cmd" in
  health)
    if [[ "$MODE" == isolated ]]; then
      "$S" health
    else
      gb -c 'from app.core.config import get_settings; from sqlalchemy import create_engine,text; from redis import Redis; import httpx; s=get_settings(); assert s.network_profile=="offline"; engine=create_engine(s.database_url); conn=engine.connect(); assert conn.scalar(text("select 1"))==1; conn.close(); assert Redis.from_url(s.redis_url).ping(); c=httpx.Client(trust_env=False,timeout=10); r=c.get(s.ollama_base_url+"/api/tags"); r.raise_for_status(); print("PostgreSQL, Redis, Ollama OK"); print("Models:", [m["name"] for m in r.json()["models"]]); r=c.get(s.frontend_url); r.raise_for_status(); print("Frontend HTTP",r.status_code)'
      echo 'Check API /health and worker readiness using your host LAB service manager.'
    fi
    ;;
  regressao) tests tests/test_provider_r1.py tests/test_provider_factories.py tests/test_provider_portability.py tests/test_provider_openai_compatible.py tests/test_agent_runtime_grounding.py ;;
  no-db) tests -m no_db ;;
  integracao) tests tests/test_embedding_space.py tests/test_vector_retrieval.py tests/test_agent_runtime_tools.py tests/test_agent_runtime_router.py ;;
  completo) tests ;;
  frontend)
    if [[ "$MODE" == isolated ]]; then
      "$S" run bash -c 'cd ../frontend && npm run lint && npm test && VITE_API_URL=http://localhost:8000/api/v1 npm run build'
    else
      cd "$SOURCE/frontend"
      npm run lint
      npm test
      # Do not rebuild a live frontend with the wrong API URL.
      : "${GB_FRONTEND_API_URL:?set the host LAB API URL, including /api/v1}"
      VITE_API_URL="$GB_FRONTEND_API_URL" npm run build
    fi
    ;;
  fake) gb scripts/evaluate_router.py --provider fake --mode llm --check "$@" ;;
  smoke) gb scripts/ollama_smoke.py ;;
  planner) gb scripts/evaluate_router.py --provider ollama --mode llm --check "$@" ;;
  tools) gb scripts/evaluate_router.py --provider ollama --mode tools --check "$@" ;;
  debug) [[ $# == 2 ]] || exit 2; gb scripts/debug_agent_message.py --email "$1" --message "$2" --planner ;;
  seed) [[ $# == 1 ]] || exit 2; gb scripts/seed_barbershop_knowledge_demo.py --email "$1" ;;
  index) [[ $# == 1 ]] || exit 2; gb scripts/index_structured_knowledge.py --email "$1" --base 'Barbearia Vintage Demo' ;;
  *) echo "Unknown command: $cmd" >&2; exit 2 ;;
esac
