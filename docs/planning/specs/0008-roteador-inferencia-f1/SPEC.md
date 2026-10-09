# 0008 — Roteador por inferência, fase 1: planner com saída estruturada

| Campo | Valor |
|---|---|
| Status | aprovada |
| Branch | `feat/0008-roteador-inferencia-f1` |
| Item do ROADMAP | K1 item 3 (evolução do AI Engine); [0001](../0001-conhecimento-rag-roteamento/SPEC.md) §4.6 |
| Criada em | 2026-10-09 |
| Aprovada em | 2026-10-09 |

Depende de: [0005](../0005-prompt-e-contexto/SPEC.md) e
[0006](../0006-catalogo-consulta/SPEC.md) concluídas.

## Problema

Hoje a intenção é decidida antes do modelo por três camadas (regex,
embeddings de exemplos, LLM pequeno com calibração e políticas), com uma
segunda família de detectores na agenda (`scheduling/policy.py`, dez funções
`_is_*` em `agent_runtime/scheduling.py`) e atalhos por regex no pipeline
("sim" para oferta de humano). São ~3.500 linhas, `detect_intent` roda três
vezes por mensagem e nenhuma camada vê o histórico ou o estado da conversa.
Cada frase nova que erra vira regex + exemplo + caso de regressão.

## Objetivo

Uma única chamada de **planner** com saída JSON validada decide a rota do
turno vendo histórico e estado; o código determinístico fica com guardrails
e execução. O roteador atual permanece atrás de flag como fallback por uma
release.

## Fora de escopo

- `tools`/function calling no modelo principal (0009);
- remoção do roteador atual e dos detectores (0009);
- mudanças no especialista de agenda V2 além de aceitar sinais do planner.

## Comportamento esperado

### 1. Contrato do planner (`agent_runtime/planner.py`)

```python
class PlannerRoute(StrEnum):
    ANSWER = "answer"          # dúvida respondida com conhecimento/Ficha
    CATALOG = "catalog"        # pergunta sobre itens, preço, duração, disponibilidade
    SCHEDULING = "scheduling"  # marcar, consultar, cancelar, perguntar como funciona
    HUMAN = "human"            # pedido de pessoa/atendente
    CLARIFY = "clarify"        # ambíguo demais para agir
    SOCIAL = "social"          # saudação, agradecimento, despedida, ok, identidade
    HUMAN_OFFER_REPLY = "human_offer_reply"  # resposta a uma oferta pendente de humano

class PlannerDecision(BaseModel):
    route: PlannerRoute
    confidence: float = Field(ge=0, le=1)
    needs_retrieval: bool = False
    retrieval_query: str | None = Field(default=None, max_length=300)
    catalog_query: CatalogQueryPayload | None = None     # text, kind, category, max_price, min_price, sort
    scheduling_signal: SchedulingSignal | None = None    # operation: create|status|cancel|info; service_text; date_text; period; time_text
    human_offer_reply: Literal["accept", "decline"] | None = None
    social_kind: Literal["greeting", "thanks", "farewell", "acknowledgement", "identity", "clarification_request"] | None = None
    reason: str = Field(default="", max_length=200)   # opcional: modelos pequenos podem omitir
```

`PlannerDecision.model_json_schema()` é o `response_format` enviado ao
provider (`chat(..., response_format=schema)`), com `additionalProperties:
false`.

### 2. Entrada do planner

```python
@dataclass(frozen=True)
class PlannerInput:
    message: str
    history: list[ChatMessage]        # últimos AGENT_ROUTER_HISTORY_MESSAGES (default 6)
    state: PlannerState
    business_name: str | None
    catalog_hint: list[str]           # até 15 nomes/categorias do catálogo do Agent
    appointments_enabled: bool

@dataclass(frozen=True)
class PlannerState:
    human_offer_pending: bool
    scheduling_session_state: str | None   # collecting|offering_slots|awaiting_confirmation|None
    scheduling_memory_summary: str | None  # "serviço: Corte; data: 12/10; 3 horários ofertados"
```

Prompt do planner (`planner.py::build_planner_messages`): `system` curto com
as definições de rota (texto fixo versionado no módulo), regras ("não
responda ao cliente", "se houver oferta de humano pendente e a mensagem for
sim/não/variações, use human_offer_reply", "com sessão de agenda aberta,
prefira scheduling salvo mudança clara de assunto", "em dúvida entre ação e
pergunta, clarify"), nomes de catálogo e estado; `history` como mensagens;
`user` com a mensagem atual.

### 3. Execução

```python
def plan_turn(input: PlannerInput, *, settings, provider=None) -> PlannerOutcome
# PlannerOutcome(decision: PlannerDecision | None, source: "llm"|"fallback", latency_ms, error_code)
```

- provider: `build_router_provider(settings)` usando as variáveis
  `AGENT_ROUTER_*` (abaixo), modelo pequeno por padrão;
- timeout `AGENT_ROUTER_TIMEOUT_SECONDS` (default 4);
- JSON inválido, schema inválido (`ValidationError`), timeout ou erro HTTP
  → `decision=None, source="fallback", error_code` em
  (`timeout`, `invalid_json`, `schema_violation`, `provider_error`);
- `confidence < AGENT_ROUTER_MIN_CONFIDENCE` (default 0,55) → rota forçada
  para `clarify`, mantendo os campos extraídos.

### 4. Runtime (`agent_runtime/runtime.py`)

Com `AGENT_ROUTER=llm`:

```text
1. guardrails pré (determinísticos):
   - mensagem vazia/anexo sem texto → resposta fixa curta
   - HUMAN_PATTERNS atuais (pedido explícito) → human (sem planner)
2. plan_turn(...)
   - source="fallback" → roteador atual (classify_intent + capabilities), warning "router_fallback:<error_code>"
3. executor por rota:
   human              → WAITING_HUMAN com a mensagem atual de handoff
   human_offer_reply  → accept → handoff; decline → mensagem atual de recusa (textos saem de pipeline.py para agent_runtime/replies.py)
   social             → instant_responses por social_kind (sem detect_intent)
   clarify            → mensagem de esclarecimento atual
   scheduling         → AppointmentCapabilityV2.handle(context com planner_signal); se appointments_enabled=false e operation != info → APPOINTMENT_DISABLED_MESSAGE; operation=info → segue para answer com retrieval_query
   catalog            → lookup(CatalogLookupQuery do payload) + search_knowledge(retrieval_query) → modelo
   answer             → search_knowledge(retrieval_query or message) → modelo
4. guardrails pós: validator (inclusive leak_check), oferta de humano
```

- `AgentTurnContext` ganha `planner: PlannerDecision | None`.
- `AppointmentCapabilityV2` usa `context.planner.scheduling_signal` para
  preencher memória (`service_text` → `_match_service`, `date_text` →
  `_extract_target_date`, `period`, `time_text`) **antes** dos detectores
  atuais; quando o planner está presente, os detectores `_is_catalog_question`
  e `_is_available_days_question` são pulados (o planner já roteou).
- `engine.run_for_agent` ganha parâmetros opcionais `retrieval_query` e
  `catalog_query`; `answer_if_instant` e o guardrail regex de agenda só rodam
  quando `AGENT_ROUTER=deterministic`.
- `pipeline.py` deixa de interceptar a oferta de humano quando
  `AGENT_ROUTER=llm` (o planner decide via `human_offer_pending`); com
  `deterministic`, mantém o comportamento atual.
- Com `AGENT_ROUTER=deterministic` (default nesta spec), nada muda.

### 5. Telemetria

`ai_usage_records` ganha `origin=router` para a chamada do planner (modelo,
tokens, duração, `failure_code`). O turno grava em `warning_codes`:
`router:<route>`, `router_source:<llm|fallback>`, e `router_fallback:<code>`
quando houver. `scripts/debug_agent_message.py` imprime a decisão do planner.

### 6. Avaliação

- `evaluations/router_cases.json` substitui `intent_cases_50.json` **como
  fonte do roteador llm**; o arquivo antigo continua protegendo o roteador
  determinístico até 0009. Formato:

```json
{"id": "price_001", "group": "catalog",
 "history": [], "state": {"human_offer_pending": false, "scheduling_session_state": null},
 "message": "qual o mais barato de barba?",
 "expected": {"route": "catalog", "catalog_query": {"sort": "price_asc"}}}
{"id": "offer_001", "group": "human_offer",
 "history": [{"role":"assistant","content":"Quer que eu chame um atendente?"}],
 "state": {"human_offer_pending": true},
 "message": "pode sim", "expected": {"route": "human_offer_reply", "human_offer_reply": "accept"}}
```

  Conteúdo mínimo: as 50 frases atuais convertidas (mapa de intenção →
  rota em `scripts/convert_intent_cases.py`, rodado uma vez e apagado), mais
  ≥ 30 casos com histórico/estado cobrindo: oferta de humano pendente
  (aceita/recusa/ignora), sessão de agenda aberta com mudança de assunto,
  "sim" confirmando slot, pergunta de catálogo com sort/filtro, pergunta
  institucional sem FAQ, follow-up dependente de histórico ("e o outro?").
- `scripts/evaluate_router.py` e `make local-eval-router`: roda os casos
  contra o provider real, imprime acurácia por grupo, latência p50/p95,
  taxa de fallback, e `--json`. Campos de `expected` são comparados por
  subconjunto (só os informados).
- `tests/test_router_cases.py`: valida o arquivo (ids únicos, rotas válidas)
  e roda o **executor** com um planner fake que devolve `expected` para
  garantir que cada rota leva à capability certa (não chama modelo).
- Meta para trocar o default para `llm` (registrada em `STATE.md` ao
  atingir): acurácia ≥ 95 % nas 50 frases convertidas, ≥ 90 % nos casos com
  estado, p95 ≤ 2,5 s, fallback ≤ 3 % em 3 execuções consecutivas do
  `local-eval-router`.

### 7. Variáveis

```env
AGENT_ROUTER=deterministic            # deterministic | llm
AGENT_ROUTER_PROVIDER=ollama
AGENT_ROUTER_MODEL=qwen3.5:4b
AGENT_ROUTER_BASE_URL=
AGENT_ROUTER_API_KEY=
AGENT_ROUTER_TIMEOUT_SECONDS=4
AGENT_ROUTER_MIN_CONFIDENCE=0.55
AGENT_ROUTER_HISTORY_MESSAGES=6
```

## Critérios de aceite

- **CA-1** `PlannerDecision.model_json_schema()` é enviado como `format`;
  payload com campo extra ou `route` inválida → `schema_violation` e
  fallback (teste com provider fake).
- **CA-2** Timeout do provider → `error_code=timeout`, fallback ao roteador
  determinístico e warning `router_fallback:timeout`; a resposta ao cliente
  é a mesma do modo `deterministic` (teste comparando as duas execuções).
- **CA-3** `confidence=0.3` → rota `clarify` com mensagem de esclarecimento.
- **CA-4** Pedido explícito de humano (`HUMAN_PATTERNS`) não chama o planner
  (provider fake conta 0) e gera handoff.
- **CA-5** `human_offer_pending=true` + planner `human_offer_reply=accept` →
  handoff com `human_offer_accepted`; `decline` → mensagem de recusa; o
  pipeline não usa `_confirms_human_offer` quando `AGENT_ROUTER=llm`.
- **CA-6** Rota `social` com `social_kind=greeting` responde a saudação sem
  `detect_intent` e sem modelo principal.
- **CA-7** Rota `catalog` com `catalog_query.sort=price_asc` chama `lookup`
  com esse sort e inclui itens no prompt do modelo principal.
- **CA-8** Rota `scheduling` com `appointments_enabled=false` e
  `operation=create` → `APPOINTMENT_DISABLED_MESSAGE`; `operation=info` →
  resposta pelo conhecimento; com sessão V2 aberta e `scheduling_signal`
  contendo `service_text` e `date_text`, a memória da sessão recebe
  `service_id` e `target_date` antes de chamar o especialista.
- **CA-9** Rota `answer` usa `retrieval_query` reescrita na busca (fake de
  `search_knowledge` recebe a query do planner, não a mensagem crua).
- **CA-10** `AGENT_ROUTER=deterministic` mantém todos os testes atuais do
  pipeline e do Playground passando sem alteração.
- **CA-11** `ai_usage_records` registra `origin=router` com duração e
  `failure_code` em falha.
- **CA-12** `router_cases.json` válido (ids únicos, rotas válidas, ≥ 80
  casos, ≥ 30 com `history` ou `state`); `test_router_cases.py` leva cada
  rota à capability correta com planner fake.
- **CA-13** `make local-eval-router` executa e imprime acurácia por grupo,
  p50/p95 e taxa de fallback (teste do script com provider fake via
  `--provider fake`).
- **CA-14** `debug_agent_message.py` imprime `route`, `confidence`,
  `reason` e os campos extraídos.
- **CA-15** Docs: `CONVERSATION_FLOW.md` reescrito com o fluxo
  planner → executor → guardrails e a seção de avaliação do roteador;
  `ARCHITECTURE.md`; `.env.example`; `TECNICO.md`; `MAPA.md`; `STATE.md`
  com a meta de troca do default.

## Impacto

| Área | Mudança |
|---|---|
| Módulos | `agent_runtime/planner.py` novo; `agent_runtime/replies.py` novo (textos fixos); `agent_runtime/runtime.py`; `agent_runtime/capabilities.py`; `agent_runtime/scheduling.py`; `ai/engine.py`; `ai/provider.py` (`build_router_provider`); `ai/models.py`; `conversations/pipeline.py`; `core/config.py`; `scripts/evaluate_router.py`; `scripts/debug_agent_message.py`; `evaluations/router_cases.json`; `Makefile` |
| Tabelas e migration | nenhuma (`origin` é string) |
| Variáveis de ambiente | `AGENT_ROUTER*` (8) |
| API | nenhuma |
| Frontend | Playground exibe `router:<route>` nos avisos quando presente |
| Workers e scripts | scripts acima |

## Decisões tomadas

- Planner separado da resposta (duas chamadas) nesta fase: funciona com
  qualquer modelo que aceite `format`; a variante com `tools` fica para 0009.
- Fallback para o roteador atual, não para `clarify`: falha de
  infraestrutura não deve degradar a conversa.
- Pedido explícito de humano continua por regex antes do planner: é o
  guardrail mais barato e de maior consequência.

## Riscos e pontos em aberto

- Qualidade do `qwen3.5:4b` em JSON com schema; alternativa é apontar
  `AGENT_ROUTER_MODEL` para um modelo maior e medir custo no eval.
- Latência somada (planner + resposta); medida pelo eval e pela telemetria
  antes de trocar o default.
- Enquanto o default for `deterministic`, dois caminhos coexistem; 0009
  encerra isso.
