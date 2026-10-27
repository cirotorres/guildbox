# 0002 — Plano de execução

| Campo | Valor |
|---|---|
| Spec | [SPEC.md](SPEC.md) |
| Branch | `fix/0002-baseline-verde` (executada em `feat/refactor-0002-0009`, ver guia mestre) |
| Iniciado em | 2026-10-27 |
| Concluído em | 2026-10-27 (verde na branch de refatoração; sem merge) |

## Baseline

Esta spec **é** a baseline; a tabela registra o estado vermelho de partida.

| Verificação | Comando | Resultado | Data |
|---|---|---|---|
| Lint | `ruff check .` | 9 avisos | 2026-10-09 |
| Testes | `pytest -q` (`.env` de `.env.example` + `DATABASE_URL*` locais) | 26 falhas, 348 aprovados, 200 s | 2026-10-09 |
| Testes | `pytest -q` (`.env` de desenvolvimento) | 36 falhas, 338 aprovados, 349 s, chamadas reais ao Ollama | 2026-10-09 |
| Schema | `alembic check` | sem diferenças | 2026-10-09 |

### Re-medição no HEAD real (emenda E1 do guia mestre)

HEAD `7c7212b` (árvore limpa), worktree dedicada com bancos próprios
`guildbox_elm`/`guildbox_elm_test` no `guildbox-pg-dev`, venv local com as
mesmas versões da venv da raiz, `.env` derivado de `.env.example`.

| Verificação | Comando | Resultado | Data |
|---|---|---|---|
| Lint | `ruff check .` | 9 avisos | 2026-10-27 |
| Contagem | `pytest -q --co -q` | 374 coletados | 2026-10-27 |
| Testes | `pytest -q` (`.env` de `.env.example`) | 26 falhas, 348 aprovados, 246 s; mesmos 26 da SPEC §2 | 2026-10-27 |
| Schema | `alembic check` | sem diferenças; head `b6a4f8d2c913` | 2026-10-27 |

A baseline histórica continua válida; nenhuma diferença numérica. A
execução com `.env` de desenvolvimento **não** foi re-medida antes de T1
para não disparar chamadas reais pagas ao Ollama Cloud; ela é medida depois
de T1, quando a suíte já não acessa a rede.

## Ordem

```text
T1 isolamento do ambiente (conftest) ─ T2 reexecutar e reclassificar
T3 grupo "teste" (FAQ direta, V1 confirmação, V2 dd/mm, zernio, api)
T4 item 12 ─ T5 item 14 ─ T6 itens 21–23 ─ T7 item 24 + Ruff
T8 docs
```

T2 é obrigatório: depois de T1, a tabela da SPEC §2 pode encolher (itens 3 e
4 devem passar) ou revelar causa diferente; a tabela é atualizada em
"Desvios do plano" antes de T3.

## Tarefas

### T1 — Isolamento do ambiente

- Critérios cobertos: CA-2, base de CA-1
- Arquivos: `tests/conftest.py`, `tests/test_conftest_isolation.py`,
  `app/ai/provider.py` (aceitar `transport` padrão via função
  `default_transport()` monkeypatchável; já existe o parâmetro `transport`).
- [ ] **Red**: `test_unmocked_provider_call_fails_fast` falha hoje porque
      sem `OLLAMA_API_KEY` o erro é `ValueError`, não `AIProviderError`, e
      com chave a chamada tenta a rede. Comando:
      `pytest -q tests/test_conftest_isolation.py`.
- [ ] **Green**: variáveis fixadas em `conftest.py` antes de `from app...`;
      `MockTransport` que levanta `ConnectError`; fixture `fake_embeddings`
      autouse com marcador de exclusão `real_embedding_contract` registrado
      em `pyproject.toml`.
- [ ] **Refactor**: nenhum.
- [ ] **Commit**: `test: suíte independente do .env e sem rede`

### T2 — Reexecução e reclassificação

- Critérios cobertos: CA-5
- [ ] Rodar `pytest -q` e `pytest -q --co -q | wc -l` (contagem).
- [ ] Atualizar a tabela em "Desvios do plano" com o que mudou após T1.
- [ ] Sem commit próprio (registro no PLANO).

### T3 — Grupo "teste": alinhar expectativas ao comportamento atual

- Critérios cobertos: CA-5, CA-6
- Arquivos: `tests/test_ai_playground.py` (item 1),
  `tests/test_conversation_pipeline.py` (itens 2, 5–11, 13, 15, 16),
  `tests/test_scheduling_agent_v2_runtime.py` (17–19),
  `tests/test_scheduling_api.py` (20, após conferir `API.md`),
  `tests/test_zernio_adapter.py` (25), `tests/test_zernio_webhook.py` (26).
- [ ] **Red**: os testes falham como na tabela.
- [ ] **Green**: cada teste ajustado mantém o **objetivo original** (ex.:
      item 2 continua provando que o histórico entra no prompt usando uma
      mensagem sem FAQ forte como "Me fala do atendimento de vocês").
- [ ] **Refactor**: extrair helper `_message_without_faq_match()` em
      `tests/test_conversation_pipeline.py` (código de teste, não de
      produção) para evitar repetir a frase.
- [ ] **Commit**: `test: alinha expectativas de FAQ direta, agenda V1 e V2`

### T4 — Item 12: falha interna deve propagar

- Critérios cobertos: CA-5
- Arquivos: `app/conversations/pipeline.py`, `tests/test_conversation_pipeline.py`.
- [ ] Investigar: por que `RuntimeError` de `run_for_agent` não propaga.
      Hipóteses: (a) `run_agent_turn` captura `Exception`; (b) a mensagem
      "Qual é o horário?" é resolvida por capability/instant antes de
      `run_for_agent`. Nota: `answer_if_instant` só cobre sociais, e FAQ
      direta é interna a `run_for_agent`; logo (b) só vale se uma
      capability responder.
- [ ] **Red/Green** conforme a hipótese confirmada; se (a), remover o
      `except` genérico ou relançar após liberar o lease.
- [ ] **Commit**: `fix(conversations): falha interna propaga sem duplicar mensagem` **ou** `test: ...` conforme decisão, com motivo.

### T5 — Item 14: extractor opcional

- Critérios cobertos: CA-5
- Arquivos: `app/scheduling/conversation.py` ou teste.
- [ ] Investigar com `make local-debug-agent-message` e o teste isolado.
- [ ] **Red/Green** conforme decisão.
- [ ] **Commit** com motivo.

### T6 — Itens 21–23: parser e resolver V1

- Critérios cobertos: CA-5
- Arquivos: `app/scheduling/policy.py` (21), `app/scheduling/resolver.py`
  (22, 23), `tests/test_scheduling_core_units.py`.
- [ ] **Red**: os três testes como estão (21 e 23 são código por decisão da
      SPEC; 22 após investigação).
- [ ] **Green**: 21 → aceitar "às 15 horas"/"15 horas" no padrão de
      operação; 23 → com dois candidatos de serviço acima do limiar e sem
      diferença clara, `service_matched=False` e `service_candidates`
      preenchidos; 22 → conforme investigação.
- [ ] **Commit**: `fix(scheduling): operação com hora por extenso e ambiguidade de serviço`

### T7 — Item 24 e Ruff

- Critérios cobertos: CA-3, CA-5
- Arquivos: `tests/test_scheduling_core_units.py`, `app/scheduling/conversation.py`,
  migrations com `I001`, `tests/test_intent_evaluation_cases.py`.
- [ ] **Red**: `ruff check .` com 9 avisos.
- [ ] **Green**: mover a asserção de `responses.confirmation` para
      `test_responses_format_scheduling_messages`; `ruff check --fix`;
      remover imports sem uso.
- [ ] **Commit**: `chore: ruff limpo`

### T8 — Documentação

- Critérios cobertos: CA-7
- Arquivos: `docs/backend/TECNICO.md`, `docs/DEVELOPMENT.md`,
  `docs/planning/QUADRO.md`, `docs/HISTORY.md`.
- [ ] **Commit**: `docs: baseline verde`

## Desvios do plano

### T1 — lista de variáveis fixadas ampliada

Além da lista da SPEC §1, `conftest.py` fixa também chaves/URLs dos
provedores dedicados (classificador, extractor, V2), `ZERNIO_API_KEY`,
`ZERNIO_WEBHOOK_SECRET`, `ZERNIO_SEND_ENABLED`, `ZERNIO_CONNECT_CALLBACK_URL`
e `RESEND_API_KEY` com os valores do `.env.example`, e `REDIS_URL` numa porta
local fechada. Motivo: o `.env` de desenvolvimento tem `zernio_auto`,
`ZERNIO_SEND_ENABLED=true` e chave real da Zernio; sem fixar, um teste não
mockado poderia alcançar a Zernio ou publicar jobs num Redis/worker real.
O transporte que falha é resolvido em `OllamaProvider._post`
(`self.transport or default_transport()`), de modo que provedores
construídos antes da fixture também ficam cobertos.

### T2 — reclassificação após T1

| Execução | Resultado |
|---|---|
| `.env` de `.env.example` | 24 falhas, 355 aprovados (379 coletados = 374 + 5 de isolamento), 248 s |
| `.env` de desenvolvimento | 24 falhas, 355 aprovados, 257 s, **mesmo conjunto de falhas**, sem chamadas reais |

- Itens 3 e 4 passaram com `fake_embeddings` (decisão "ambiente" confirmada).
- Os outros 24 itens continuam falhando pela causa da SPEC §2; nenhum teste
  antes verde quebrou com os embeddings determinísticos, então nenhum teste
  precisou do marcador `real_embedding_contract` além do próprio teste de
  isolamento.

### T3 — causa real diferente da SPEC em parte do grupo "teste"

A SPEC atribui os itens 2, 7–11, 25 e 26 à FAQ direta. A causa observada é
outra: "Qual é o horário?", "Esse horário também vale na sexta?" e o texto
da fixture Zernio ("Olá, gostaria de saber o horário.") contêm "horário",
caem em `appointment_ambiguous` e são convertidos em
`clarification_required`; o runtime responde a pergunta de esclarecimento
sem chamar `run_for_agent`. Comportamento documentado
(`TECNICO.md`, limiar 1.01 de `appointment_ambiguous`, commit `8032564`),
portanto a decisão continua **teste**. Só os itens 5 e 6 ("…horário de
atendimento?") e a fixture de `channel_events` (item 11) são FAQ direta.

Aplicação:

- helper `_message_without_faq_match()` com duas perguntas que casam a FAQ
  de `_setup` só lexicalmente (0,583 e 0,536, abaixo de 0,70) e por isso
  chegam ao modelo; o objetivo original (IA chamada, histórico no prompt,
  sem duplicata, lease, reset de memória) continua asserido;
- item 2: primeiro turno usa `FAQ_DIRECT_MESSAGE` (FAQ direta, sem modelo) e
  o segundo chega ao modelo com o primeiro no histórico, preservando as
  asserções originais de 1 prompt e 1 `AIUsageRecord`;
- itens 11, 25 e 26: o texto do payload é trocado dentro do teste; as
  fixtures compartilhadas não mudam;
- item 1: modelo chamado uma vez, FAQ institucional como primeira fonte e
  presente no prompt;
- item 13: segundo turno espera a oferta agrupada;
- item 16: além de "Posso confirmar", o rascunho termina em
  `awaiting_confirmation` (antes `awaiting_slot`), consequência direta da
  confirmação direta;
- item 15: com a confirmação direta no 2º turno, o 3º ("Tem horário de
  tarde?") mantém a proposta de 15:00 e o 4º ("Pode ser com a Ana") cai no
  aviso de assunto paralelo, porque `resolver.extract_professional_name` só
  procura o nome em `offered_slots`. A SPEC classifica o item como teste e
  exclui mudança de produto fora da tabela; o teste reflete o comportamento
  atual com `# TODO 0002: ver QUADRO` e a lacuna foi registrada na candidata
  de agenda (QUADRO, ordem 2). O objetivo do teste (profissional + hora no
  5º turno) continua verificado;
- itens 17–19: só as linhas da lista de oferta passam para `dd/mm`; a
  confirmação continua em `dd/mm/aaaa`;
- item 20: `API.md` (criação manual, passo 4 e exemplo) trata
  `idempotency_key` como obrigatório → teste; incluído também na segunda
  requisição do mesmo teste (a de sobreposição), que daria 422 em vez de 409.

### T4 — item 12 (investigar): decisão **teste**, não código

Hipótese (a) refutada: `pipeline.process_inbound_message` envolve
`_process_claimed_message` em `try/finally`, libera o lease e propaga a
exceção; `runtime.run_agent_turn` não captura nada, e os `except Exception`
de `agent_runtime/scheduling.py` são internos da V2, fora do caminho padrão
V1. A causa é a variante de (b): "Qual é o horário?" vira
`clarification_required` e o runtime responde antes de `run_for_agent`, então
o `RuntimeError` simulado nunca dispara. Com `_message_without_faq_match()`
(T3) o teste prova de novo que a falha propaga, que nenhuma mensagem
outbound é gravada e que o retry recupera sem duplicar. Sem commit de código
próprio; a mudança de teste está no commit da T3.

### T5 — item 14 (investigar): decisão **código** + data relativa no teste

O fluxo não mudou para confirmação direta (o teste já esperava "Posso
confirmar") e `appointments_enabled`/rascunho são respeitados. A causa é
`policy.looks_like_scheduling_operation`: o extractor enriquece o texto com
data numérica (`30/07/2026 15h`) e nenhum padrão de operação aceitava
"dd/mm[/aaaa] … hora", só "dia N … hora" ou dia da semana … hora. Pela
documentação (`features/SCHEDULING.md`, `HISTORY.md` 2026-07-29), o
extractor enriquece o parser determinístico e o teste cobre o uso dele sem
IA geral, portanto o código muda: novo padrão
`\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b.*\b(\d{1,2})(h|hora|horas|:\d{2})\b`. Teste
unitário novo
`test_policy_treats_numeric_date_with_time_as_scheduling_operation`
(Red observado, Green), incluindo um caso negativo ("Vocês abrem no feriado
de 12/10?").

Desvio adicional: com a policy corrigida, o teste caía em "não encontrei
horários" porque o extractor mockado devolvia a data fixa `30/07/2026`, já
no passado em 2026-10-27. O teste passou a usar uma data relativa (hoje + 3
dias). É dependência de relógio do próprio teste, não regressão.

### T6 — itens 21–23

- **21 (código)**: os padrões "dia N … hora", "dd/mm … hora" e "dia da
  semana … hora" de `policy.looks_like_scheduling_operation` passam a
  aceitar espaço entre número e unidade (`15 horas`, `15 h`). Falha
  secundária revelada no mesmo teste, escondida atrás da primeira asserção
  desde `3e42d5d`: `parser.is_light_touch("Olá tudo bem")` recebia texto
  cru, mas o contrato (`normalized: str`) e todo chamador de produção passam
  texto normalizado → **teste** ajustado para `parser.normalize(...)`.
- **22 (investigado → código)**: a causa não é `service_matched` (vem
  `True`), e sim `professional_matched=False`. `apply_extraction` tratava
  "serviço definido pela primeira vez" como troca de serviço e descartava
  `offered_slots` antes de procurar o profissional neles. Lógica presente
  desde `3e42d5d`, não regressão de `8032564`. Agora só uma troca para
  *outro* serviço invalida a oferta. No fluxo V1 real não muda nada, porque
  oferta sempre exige serviço; o contrato do resolver fica coerente.
- **23 (código)**: a SPEC cita "regra 29 de `PRODUCT.md`", que trata de
  outra coisa (o LLM nunca grava reserva). A regra aplicável é
  `features/SCHEDULING.md`: "quando a descrição do cliente combina com mais
  de um serviço, o Agent não escolhe por impulso". Causa: o score usa o
  máximo por campo, e "Plano inicial" vencia porque a descrição dele cobre a
  frase inteira, embora "Consulta inicial" também cubra todos os termos
  somando nome e descrição. Novo `_services_covering_all_terms`: com mais de
  um serviço cobrindo todos os termos, `match_service` não escolhe e
  `_service_candidates` lista esses serviços na ordem do ranking. O teste
  vizinho de match por descrição continua verde (só um serviço cobre).

Regressão da área (`test_scheduling*`, pipeline, classificador, avaliação
de intenções, playground): 170 aprovados, 1 falha (item 24, T7).

## Verificação final

| Verificação | Comando | Resultado | Data |
|---|---|---|---|
| Lint | `ruff check .` | All checks passed! | 2026-10-27 |
| Testes (exemplo) | `pytest -q` com `.env` de `.env.example` | 380 passed, 0 failed, 201,8 s | 2026-10-27 |
| Testes (dev) | `pytest -q` com `.env` de desenvolvimento | 380 passed, 0 failed, 244,1 s, sem chamada externa | 2026-10-27 |
| Contagem | `pytest -q --co -q` (≥ 374) | 380 coletados (374 + 5 de isolamento + 1 de policy) | 2026-10-27 |
| Schema | `alembic check` | No new upgrade operations detected; head `b6a4f8d2c913` | 2026-10-27 |

| Critério | Evidência | Resultado |
|---|---|---|
| CA-1 | duas execuções acima, mesmo resultado (0 falhas) | ✅ (o "em `main` após o merge" fica para a revisão final; o guia mestre proíbe merge neste ciclo) |
| CA-2 | `test_conftest_isolation.py::test_unmocked_provider_call_fails_fast` (+ embed, settings fixadas, fake de embeddings, marker) | ✅ 5 passed |
| CA-3 | `ruff check .` | ✅ |
| CA-4 | `alembic check` | ✅ |
| CA-5 | 26 itens: 2 ambiente (3, 4), 18 teste (1, 2, 5–13, 15–20, 24, 25, 26), 4 código (14, 21, 22, 23); os três "investigar" (12, 14, 22) registrados em Desvios | ✅ |
| CA-6 | `git diff 7c7212b HEAD -- backend/tests` sem `skip`/`xfail` adicionados (0); nomes de teste da base todos presentes; 380 ≥ 374 | ✅ |
| CA-7 | `TECNICO.md`, `DEVELOPMENT.md`, `MAPA.md`, `STATE.md`, `HISTORY.md`, `QUADRO.md` | ✅ |

## Encerramento

- [x] `docs/STATE.md` (linha de backend: suíte verde)
- [x] `docs/backend/TECNICO.md` (e `MAPA.md`, seção de testes)
- [x] `docs/DEVELOPMENT.md`
- [x] entrada em `docs/HISTORY.md`
- [ ] merge em `main` e branch apagada — **não se aplica neste ciclo** (guia
      mestre: NO MERGE; integração é decisão posterior à revisão final)
- [x] `docs/planning/QUADRO.md` atualizado
