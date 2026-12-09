# GuildBox offline nativo e provedores independentes (spec 0010 — candidata)

Status: candidata em revisão independente. Não integrada à branch pai.

## 1. Configuração por função (D01/D02)

Quatro funções escolhem provedor de forma independente, sempre no servidor:

| Função | Seletor | URL / modelo / chave |
|---|---|---|
| Chat principal (engine/Playground) | `AI_PROVIDER` | Ollama: `OLLAMA_BASE_URL`, `OLLAMA_CHAT_MODEL`, `OLLAMA_API_KEY` · OpenAI-compatible: `OPENAI_COMPATIBLE_BASE_URL`, `OPENAI_COMPATIBLE_CHAT_MODEL`, `OPENAI_COMPATIBLE_API_KEY` |
| Planner (roteador) | `AGENT_ROUTER_PROVIDER` | `AGENT_ROUTER_BASE_URL`, `AGENT_ROUTER_MODEL`, `AGENT_ROUTER_API_KEY` |
| Scheduling Agent V2 | `SCHEDULING_AGENT_V2_PROVIDER` | `SCHEDULING_AGENT_V2_BASE_URL`, `SCHEDULING_AGENT_V2_MODEL`, `SCHEDULING_AGENT_V2_API_KEY` |
| Embeddings | `EMBEDDING_PROVIDER` (default `ollama`) | Ollama: `OLLAMA_EMBEDDING_BASE_URL`, `OLLAMA_EMBEDDING_MODEL`, `OLLAMA_EMBEDDING_API_KEY` · OpenAI-compatible: `OPENAI_COMPATIBLE_EMBEDDING_BASE_URL/_MODEL/_API_KEY` |

Valores aceitos nos seletores: `ollama`, `openai_compatible`. Outros valores falham
na construção do provedor (erro tipado, sem fallback automático entre fornecedores).

### Precedência de URL e chave (router, agenda e embeddings OpenAI-compatible)

1. URL própria vazia → herda URL **e** chave padrão do provedor escolhido
   (`OLLAMA_*` ou `OPENAI_COMPATIBLE_*`). Compatível com o comportamento anterior.
2. URL própria igual à padrão e chave própria vazia → herda a chave (mesmo endpoint).
3. URL própria diferente → usa **somente** a chave própria; vazia = sem `Authorization`.
   Mudança deliberada: antes a chave Cloud era herdada por qualquer host.
4. Embeddings Ollama nunca herdam a chave do chat (já era assim; agora a factory
   também não depende do provedor de chat).

### Política de endpoint (`app/core/network_policy.py`)

- Só `http`/`https`, com host; URL com usuário/senha, query ou fragmento é recusada.
- Loopback (`localhost`, 127.0.0.0/8, `::1`) **nunca** recebe chave: configuração com
  chave + loopback falha (evita mandar a chave Cloud ao Ollama local).
- Hosts sabidamente autenticados (`ollama.com`, `api.openai.com`) exigem chave.
- Sem chave, nenhum header `Authorization` (Ollama local, `http://ollama:11434` do Compose).
- Clientes HTTP com `trust_env=False` (proxies do ambiente ignorados) e sem seguir redirects.
- Mensagens de erro citam nomes de variáveis, nunca valores; `repr` dos provedores não
  contém credenciais.
- Recomendação: chave para host remoto somente por `https` (não imposto para não quebrar
  ambientes internos existentes).

### Capacidades OpenAI-compatible (P1)

Só o protocolo (`/chat/completions`, `/embeddings`) é implementado. O operador declara:
`OPENAI_COMPATIBLE_SUPPORTS_TOOLS` (false → `AIProviderToolsUnsupportedError` sem request,
o runtime cai no modo `llm`) e `OPENAI_COMPATIBLE_STRUCTURED_OUTPUT` (`json_schema` ou
`json_object` + instrução com o schema). Nenhum fornecedor real foi validado.

## 2. Perfil offline (D05)

`NETWORK_PROFILE=offline` valida as Settings na carga e recusa: URLs de IA não loopback
(inclusive router/agenda/OpenAI-compatible quando definidas), `DATABASE_URL` fora de
socket Unix/loopback, `REDIS_URL` externo, `UPSTASH_REDIS_URL`, `S3_ENDPOINT_URL`,
`DOCUMENT_STORAGE_BACKEND≠local`, `CHANNEL_DELIVERY_MODE` diferente de
`disabled`/`simulated`, `ZERNIO_SEND_ENABLED`, `ZERNIO_API_KEY` e `RESEND_API_KEY`.
Os defaults Cloud (`OLLAMA_BASE_URL=https://ollama.com`) falham fechados no perfil. Os
provedores construídos no perfil também recusam destino não loopback (defesa em profundidade).
O perfil não altera firewall nem políticas do host: o isolamento de execução vem do
namespace de rede do script abaixo.

## 3. Bootstrap nativo (D07)

Requisitos: Linux x86_64 (glibc 2.39 testada), Python ≥ 3.12, Node ^20.19 ou ≥ 22.12,
PostgreSQL 16 com `vector`, `pg_trgm`, `btree_gist`, Redis ≥ 7, Ollama ≥ 0.18,
util-linux (`unshare` sem privilégio). Medido: 8 CPUs, ~3,6 GB de RAM para os dois
modelos carregados, ~2,6 GB de disco para pesos, ~40 MB de wheels, ~32 MB de cache npm.

```bash
export GB_LAB=/caminho/fora/do/repo   # GB_WHEELHOUSE, GB_NPM_CACHE, GB_OLLAMA_MODELS opcionais
scripts/offline/guildbox-offline.sh prepare     # FASE CONECTADA (separada): wheels + cache npm
# copiar os modelos Ollama (llama3.2:3b, embeddinggemma) para $GB_LAB/ollama-models
scripts/offline/guildbox-offline.sh check       # falha listando o que falta
scripts/offline/guildbox-offline.sh netns-up    # namespace sem egress (só loopback)
scripts/offline/guildbox-offline.sh install     # venv nova (pip --no-index) + npm ci --offline
scripts/offline/guildbox-offline.sh init        # PG descartável, offline.env sintético, migrations
scripts/offline/guildbox-offline.sh start       # PG, Redis, Ollama, API, worker, frontend
scripts/offline/guildbox-offline.sh health      # readiness; código ≠ 0 se algo falhar
scripts/offline/guildbox-offline.sh stop && scripts/offline/guildbox-offline.sh netns-down
```

Endereços (somente dentro do netns): API `http://127.0.0.1:8000`, Web
`http://localhost:5173`, Ollama `127.0.0.1:11434`, PG/Redis por socket Unix em `$GB_LAB`.
Comandos ad hoc: `guildbox-offline.sh run <cmd>` (ex.: pytest, scripts de avaliação).
Locks: `backend/requirements-offline.lock.txt` (54 wheels binárias) e
`backend/build-requirements-offline.lock.txt`. O pacote do backend não é instalado: o
código roda a partir de `backend/` com `PYTHONPATH` explícito.

## 4. Embeddings, identidade e reindexação (D06)

- Modelo validado: `embeddinggemma` (768 dimensões, igual ao default e às colunas
  `Vector(768)`). Nenhuma migration é necessária.
- Identidade gravada em `embedding_model`: Ollama mantém só o nome (compatível com as
  linhas existentes); outros provedores gravam `provedor:modelo`.
- Buscas semânticas (estruturado, documentos, catálogo) filtram por identidade **e**
  dimensão: vetores de outro modelo nunca são comparados, mesmo com dimensão igual. A
  busca lexical continua; a semântica volta após reindexar.
- Trocar o modelo: ajuste a configuração e reindexe — conhecimento estruturado por
  `POST /api/v1/knowledge/bases/{id}/structured-index` (worker) ou
  `scripts/index_structured_knowledge.py`; documentos por
  `POST /api/v1/knowledge/documents/{id}/index`. Fazer primeiro em base descartável.
  Modelo com outra dimensão exige migration das colunas e não é suportado por esta entrega.

## 5. Limites conhecidos

- `llama3.2:3b` em CPU não tem paridade com `gpt-oss:120b`; ver Handoff para qualidade e
  latência medidas contra as metas da spec 0008.
- Instagram/Zernio e Resend reais dependem de rede; no perfil offline o canal é
  simulado e o e-mail vai para o console.
- pgvector nativo do Ubuntu 24.04 é 0.6.0; o teste que fixa 0.8.4 (imagem Docker) falha
  nesse ambiente (falha preexistente de ambiente, não alterada).
