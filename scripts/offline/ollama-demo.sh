#!/usr/bin/env bash
# Standalone CPU-only model demo. Does not start the GuildBox stack.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
RUNTIME="${GB_RUNTIME:-$ROOT/runtime}"
BIN="$RUNTIME/ollama/bin/ollama"
MODELS="$RUNTIME/models"
PORT="${GB_OLLAMA_PORT:-11439}"
DEMO_HOME="${GB_OLLAMA_DEMO_HOME:-$HOME/.local/share/guildbox/ollama-demo}"
MODEL=llama3.2:3b
[[ "$PORT" =~ ^[0-9]{1,5}$ ]] && (( 10#$PORT >= 1024 && 10#$PORT <= 65535 )) || {
  echo 'Choose a free loopback port from 1024 to 65535.' >&2; exit 2;
}
HOST="127.0.0.1:$PORT"
URL="http://$HOST"
die() { echo "ERRO: $*" >&2; exit 2; }
client() {
  env -i PATH=/usr/bin:/bin HOME="$DEMO_HOME" OLLAMA_HOST="$HOST" OLLAMA_NO_CLOUD=1 "$BIN" "$@"
}
case "${1:-help}" in
help|-h|--help)
  printf '%s\n' 'serve   start portable Ollama in foreground' 'status  list local models and server URL' 'chat    interactive conversation' 'ask "message"   one-shot chat' 'ps      show loaded models and CPU/GPU split' 'embed   test 768-dimensional embeddings'
  printf 'Endpoint: %s\n' "$URL"
  exit 0
  ;;
esac
[[ -x "$BIN" ]] || die "missing portable Ollama: $BIN"
[[ -f "$MODELS/manifests/registry.ollama.ai/library/llama3.2/3b" ]] || die "missing local $MODEL; no downloads"
umask 077
mkdir -p "$DEMO_HOME"
case "$1" in
serve)
  if command -v ss >/dev/null && ss -ltnH | awk -v p=":$PORT" '$4 ~ (p "$") {found=1} END {exit !found}'; then
    die "port $PORT already occupied; choose a free port, do not stop unrelated services"
  fi
  printf 'Ollama local (CPU): %s\nModel store: %s\n' "$URL" "$MODELS"
  exec env -i PATH=/usr/bin:/bin HOME="$DEMO_HOME" OLLAMA_HOST="$HOST" OLLAMA_MODELS="$MODELS" OLLAMA_NO_CLOUD=1 OLLAMA_NOPRUNE=1 OLLAMA_NUM_PARALLEL=1 OLLAMA_MAX_LOADED_MODELS=2 CUDA_VISIBLE_DEVICES=-1 HIP_VISIBLE_DEVICES=-1 ROCR_VISIBLE_DEVICES=-1 "$BIN" serve
  ;;
status) printf 'Endpoint: %s\n' "$URL"; client list ;;
ps) client ps ;;
chat|ask)
  # Check the model is registered on the selected server before running it.
  client list | awk -v m="$MODEL" '$1 == m {found=1} END {exit !found}' || die "$MODEL not available on $URL; start the demo first"
  if [[ "$1" == chat ]]; then
    client run "$MODEL"
  else
    [[ $# == 2 ]] || die 'ask requires one quoted message'
    python3 - "$URL" "$2" <<'PYCODE'
import json
import sys
import urllib.request
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
request = urllib.request.Request(
    sys.argv[1] + "/api/chat",
    data=json.dumps({"model": "llama3.2:3b", "messages": [{"role": "user", "content": sys.argv[2]}],
                     "stream": False, "options": {"num_predict": 128}}).encode(),
    headers={"Content-Type": "application/json"},
)
with opener.open(request, timeout=180) as response:
    print(json.load(response)["message"]["content"])
PYCODE
  fi
  ;;
embed)
  # Use stdlib only, without proxy, and do not request a model download.
  python3 - "$URL" <<'PYCODE'
import json
import sys
import urllib.request
base = sys.argv[1]
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
with opener.open(base + "/api/tags", timeout=5) as response:
    names = {model["name"] for model in json.load(response)["models"]}
if "embeddinggemma:latest" not in names:
    raise SystemExit("EmbeddingGemma is not available locally.")
request = urllib.request.Request(
    base + "/api/embed",
    data=json.dumps({"model": "embeddinggemma", "input": "Teste GuildBox offline"}).encode(),
    headers={"Content-Type": "application/json"},
)
with opener.open(request, timeout=120) as response:
    vectors = json.load(response)["embeddings"]
dimensions = len(vectors[0])
print(f"Embedding dimensions: {dimensions}")
if dimensions != 768:
    raise SystemExit("Unexpected embedding dimensions")
PYCODE
  ;;
*) die 'see help' ;;
esac
