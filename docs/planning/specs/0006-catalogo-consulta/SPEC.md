# 0006 — Catálogo como consulta estruturada

| Campo | Valor |
|---|---|
| Status | aprovada |
| Branch | `feat/0006-catalogo-consulta` |
| Item do ROADMAP | K6; [0001](../0001-conhecimento-rag-roteamento/SPEC.md) §4.5 |
| Criada em | 2026-10-09 |
| Aprovada em | 2026-10-09 |

Depende de: [0003](../0003-perfil-empresa-destinos/SPEC.md) concluída.
Independente de 0004 e 0005 (se 0005 ainda não existir, o bloco de catálogo
entra como fonte `PlaygroundSource` adicional; se existir, como bloco
próprio do turno).

## Problema

Produtos e serviços nascem tabelados em `catalog_items`, mas o Agent os
recebe como texto renderizado ("Nome: … Preço: …"), embedado inteiro e
ranqueado como FAQ (`retrieval.py:362-385`). Em falha do provedor o backend
re-parseia "Preço:" da própria string (`engine.py::_catalog_price_line`).
Não há como responder "qual o mais barato", "o que vocês têm de barba" ou
"tem algo até 50 reais" com dados confiáveis.

## Objetivo

Uma função de consulta estruturada do catálogo que devolve itens tipados
em JSON para o modelo escrever a resposta, e que substitui o parse de
string nos fallbacks.

## Fora de escopo

- edição de catálogo (já existe);
- integração com agenda além do que a V2 já consome;
- importação de catálogo por CSV (documentos continuam como estão).

## Comportamento esperado

### 1. `knowledge/catalog_lookup.py`

```python
@dataclass(frozen=True)
class CatalogLookupQuery:
    text: str | None            # termos livres
    kind: Literal["product", "service"] | None
    category: str | None
    max_price: Decimal | None
    min_price: Decimal | None
    sort: Literal["relevance", "price_asc", "price_desc"] = "relevance"
    limit: int | None = 5       # None = sem limite (uso interno); o endpoint HTTP impõe 1..20
    only_available: bool = False

@dataclass(frozen=True)
class CatalogLookupItem:
    knowledge_id: uuid.UUID
    knowledge_base_id: uuid.UUID
    kind: str
    name: str
    description: str | None
    category: str | None
    price_mode: str
    price_amount: Decimal | None
    currency: str
    availability: str
    notes: str | None
    duration_minutes: int | None       # serviço
    requires_scheduling: bool | None   # serviço
    sku: str | None                    # produto
    unit: str | None                   # produto
    score: float

def lookup(db, company, agent, query: CatalogLookupQuery) -> list[CatalogLookupItem]
```

Regras:

- só Bases ativas associadas ao Agent; só `knowledge.status=active`;
- relevância textual `text_score = GREATEST(similarity(name, :q),
  similarity(category, :q) * 0.8, similarity(description, :q) * 0.6)` com
  `pg_trgm` (0..1); `ilike = 1` quando `name ILIKE '%q%'`, senão 0;
  `emb` = similaridade de embedding (0..1) da fonte `kind in (product,
  service)` quando `text` tem ≥ 3 caracteres e a Base está indexada, senão 0;
- `score = min(1.0, 0.6 × text_score + 0.2 × ilike + 0.2 × emb)`;
- **corte mínimo**: item entra só se `text_score ≥ 0.2` ou `ilike = 1` ou
  `emb ≥ 0.5`; sem `text`, não há corte (listagem);
- `category` filtra por `ILIKE`; `max_price`/`min_price` filtram
  `price_amount` (itens `on_request` são incluídos ao final quando
  `sort=relevance`, excluídos nos sorts de preço);
- `sort=price_asc|price_desc` ordena por `price_amount` e, em empate,
  relevância;
- sem `text` e sem filtros → lista por nome, limitada;
- `pg_trgm`: migration `CREATE EXTENSION IF NOT EXISTS pg_trgm` e índices
  GIN `gin_trgm_ops` em `knowledge.name` e `catalog_items.category`.

### 2. Interpretação da pergunta (determinística, transitória até 0008)

`catalog_lookup.query_from_message(message) -> CatalogLookupQuery | None`:

- devolve `None` quando a mensagem não tem sinal de catálogo: sinais são
  os termos de `_PRICE_QUERY_TERMS` atuais, "tem", "vocês têm", "fazem",
  "vendem", "serviço", "produto", nomes/categorias existentes no catálogo
  (lista carregada por Company e normalizada);
- `sort=price_asc` com "mais barato", "menor preço", "econômico";
  `price_desc` com "mais caro", "premium";
- `max_price` com padrões "até R$ 50", "até 50", "no máximo 50";
- `kind` quando a mensagem diz "produto(s)" ou "serviço(s)";
- `text` = mensagem sem stop words e sem os termos de preço/sort.

Em 0008 essa função é substituída pela saída do planner; a assinatura de
`lookup` não muda.

### 3. Índice semântico e excerpt lexical do catálogo

`structured_indexing._drafts_for_base` **e** o excerpt lexical montado em
`retrieval.search_structured_knowledge` passam a renderizar produto/serviço
**sem** preço, disponibilidade, duração, SKU e unidade:

```text
Tipo: serviço
Nome: Barba completa
Categoria: Barba
Descrição: …
Observações: …
```

Preço e campos operacionais saem **sempre** da tabela via `lookup`. As
funções `retrieval._price` e `structured_indexing._price` são removidas; a
única formatação de preço é `knowledge/pricing.py::format_price`.

### 4. Uso no engine

- Após `search_knowledge`, se `query_from_message` devolver consulta, o
  engine chama `lookup` e:
  - **com 0005**: adiciona ao turno o bloco
    `CATÁLOGO CONSULTADO (JSON, dados confiáveis da tabela):` com a lista de
    itens (campos de `CatalogLookupItem` exceto ids internos; `price_amount`
    como string decimal; `duration_minutes` inteiro), e instrui no system
    "Para preço, duração e disponibilidade use somente CATÁLOGO CONSULTADO";
  - **sem 0005**: converte cada item em `PlaygroundSource(kind=product|
    service, excerpt=JSON compacto)` à frente da evidência;
  - as fontes de catálogo vindas de `search_knowledge` são removidas da
    evidência quando `lookup` devolveu itens (evita duplicar).
- `sources` da resposta incluem os itens consultados com `kind` product/
  service e `score`.
- Fallback sem provedor: `_catalog_price_fallback` passa a usar os
  `CatalogLookupItem` e formata:
  `"{name}: {preço formatado}{' · ' + duração + ' min' se serviço}"`, com
  `price_mode=starting_at` → "a partir de R$ 45,00", `on_request` → "sob
  consulta". Formatação de moeda em pt-BR via função única
  `format_price(mode, amount, currency)` reutilizada pela V2
  (`agent_runtime/scheduling.py::_format_service_price` é substituída).
- `engine._excerpt_field` e `_catalog_price_line` são removidos.

### 5. Agenda V2

`_available_services` passa a usar `lookup(kind="service",
only_available=True, limit=None)` filtrado por `requires_scheduling=True`
(mantendo o shape atual do dicionário enviado ao especialista) para que
exista um único caminho de leitura do catálogo.

### 6. Endpoint técnico

`POST /ai/agents/{agent_id}/catalog-lookup` (autenticado) com corpo
`CatalogLookupRequest` (mesmos campos de `CatalogLookupQuery`, `limit`
obrigatório em 1..20) e resposta `list[CatalogLookupItemOut]`; usado pelo
Playground técnico e pelo `debug_agent_message.py`. Não é exposto na UI de
operação.

## Critérios de aceite

- **CA-1** `lookup(text="barba")` devolve "Barba completa" e "Combo corte e
  barba" com score decrescente e **não** devolve "Pomada modeladora"
  (abaixo do corte); `text="brba"` (erro de digitação) ainda devolve "Barba
  completa" por trigram e também exclui os itens sem relação.
- **CA-2** `sort=price_asc` ordena por preço e exclui `on_request`;
  `max_price=50` exclui itens acima; `kind="product"` exclui serviços;
  `category="Barba"` filtra por categoria.
- **CA-3** Isolamento: itens de Base não associada ao Agent, Base arquivada,
  item arquivado ou outra Company não aparecem.
- **CA-4** `query_from_message("qual o mais barato de barba?")` →
  `sort=price_asc, text="barba"`; `("tem algo até 50 reais?")` →
  `max_price=50`; `("qual o endereço?")` → `None`.
- **CA-5** Índice estruturado **e** excerpt lexical de produto/serviço não
  contêm "Preço", "Disponibilidade", "Duração", "SKU" nem "Unidade" (teste
  no conteúdo do draft e na fonte retornada por `search_structured_knowledge`).
- **CA-6** Playground com pergunta de preço: o prompt enviado ao provider
  fake contém o bloco de catálogo em JSON com `price_amount` da tabela e as
  fontes de resposta incluem o item; a evidência não traz o mesmo item
  duplicado.
- **CA-7** Provedor indisponível com pergunta de preço → resposta
  "Tenho sim. Corte clássico: R$ 45,00 · 30 min." (formato pt-BR), sem
  parse de string; `starting_at` → "a partir de"; `on_request` → "sob
  consulta".
- **CA-8** `_available_services` da V2 devolve o mesmo conjunto de serviços
  agendáveis de antes, inclusive com 25 serviços cadastrados (sem truncar),
  e usa `format_price`.
- **CA-9** `POST /ai/agents/{id}/catalog-lookup` responde 200 com itens;
  `limit=21` responde 422; outra Company responde 404.
- **CA-10** Migration cria `pg_trgm` e os índices GIN; `alembic check`
  limpo.
- **CA-11** `_catalog_price_line`, `_excerpt_field`, `_format_service_price`,
  `retrieval._price`, `structured_indexing._price`, `_price_catalog_boost` e
  `looks_like_price_query` não existem mais; `ruff` limpo.
- **CA-12** `KNOWLEDGE.md` e `CONVERSATION_FLOW.md` descrevem o catálogo
  como consulta; `API.md` §10 lista o endpoint técnico.

## Impacto

| Área | Mudança |
|---|---|
| Módulos | `knowledge/catalog_lookup.py` novo; `knowledge/structured_indexing.py`; `ai/engine.py`; `ai/retrieval.py` (remoção de boosts de preço); `ai/router.py`; `ai/schemas.py`; `agent_runtime/scheduling.py` |
| Tabelas e migration | extensão `pg_trgm`; índices GIN em `knowledge.name` e `catalog_items.category` |
| Variáveis de ambiente | nenhuma |
| API | `POST /ai/agents/{id}/catalog-lookup` |
| Frontend | Playground mostra fontes de catálogo com preço vindo do item (sem mudança de contrato) |
| Workers e scripts | `debug_agent_message.py` imprime a consulta interpretada e os itens |

## Decisões tomadas

- Trigram + ILIKE antes de embedding: barato, determinístico e cobre erro
  de digitação; embedding só complementa.
- Preço nunca vem de texto embedado: evita responder valor desatualizado
  quando a Base está `pending` de reindexação.
- Interpretação determinística transitória em vez de esperar 0008: entrega
  valor agora e a assinatura de `lookup` já é a que o planner vai usar.

## Riscos e pontos em aberto

- `pg_trgm` precisa existir no PostgreSQL de produção (Neon suporta).
- Catálogos grandes (>500 itens) podem exigir paginação no `lookup`;
  fora do MVP.
