#!/usr/bin/env bash
# Read-only inventory. No installation, downloads, credentials or network probes.
set -u
printf '%s\n' '--- Linux / arquitetura / espaço ---'
uname -sm
df -h .
command -v free >/dev/null && free -h
printf '\n%s\n' '--- ferramentas disponíveis ---'
for tool in git make bash python3 python3.12 node npm ollama redis-server redis-cli unshare nsenter ip curl docker openssl; do
  command -v "$tool" || printf 'AUSENTE: %s\n' "$tool"
done
printf '\n%s\n' '--- versões ---'
python3.12 --version 2>/dev/null || true
node --version 2>/dev/null || true
npm --version 2>/dev/null || true
docker compose version 2>/dev/null || true
printf '\n%s\n' '--- PostgreSQL 16 e extensões ---'
PGBIN="${GB_PGBIN:-/usr/lib/postgresql/16/bin}"
if [[ -x "$PGBIN/postgres" ]]; then
  "$PGBIN/postgres" --version
  share="$("$PGBIN/pg_config" --sharedir 2>/dev/null || printf /usr/share/postgresql/16)"
  for ext in vector pg_trgm btree_gist; do
    if [[ -f "$share/extension/$ext.control" ]]; then
      printf '%s: presente\n' "$ext"
      grep default_version "$share/extension/$ext.control" || true
    else
      printf '%s: AUSENTE\n' "$ext"
    fi
  done
else
  echo 'PostgreSQL 16: caminho não encontrado; confira GB_PGBIN.'
fi
printf '\n%s\n' '--- artefatos (presença, não integridade) ---'
LAB="${GB_LAB:-$HOME/guildbox-offline-lab}"
WHEELS="${GB_WHEELHOUSE:-$LAB/prep/wheelhouse}"
MANIFEST="${GB_WHEELHOUSE_SHA256:-$LAB/prep/wheelhouse.sha256}"
NPM="${GB_NPM_CACHE:-$LAB/prep/npm-cache}"
MODELS="${GB_OLLAMA_MODELS:-$LAB/ollama-models}"
for path in "$WHEELS" "$MANIFEST" "$NPM/_cacache" "$MODELS/blobs" "$MODELS/manifests/registry.ollama.ai/library/llama3.2/3b" "$MODELS/manifests/registry.ollama.ai/library/embeddinggemma/latest"; do
  if [[ -e "$path" ]]; then printf 'PRESENTE: %s\n' "$path"; else printf 'AUSENTE: %s\n' "$path"; fi
done
echo 'Inventário apenas: permissões, integridade, isolamento e inferência precisam de verificações próprias.'
