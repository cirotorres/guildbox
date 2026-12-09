# GuildBox — Handoff de ciclo

## Identificação

| Campo | Valor |
|---|---|
| Ciclo | 2 — IA, RAG e roteamento (0005, 0006, 0008, 0009) |
| Data | 2026-10-27 |
| Branch | `hfi/c6a842c1-af9f-4f9a-9ff0-947c1fa9a4cc/oak` (ver "Atenção: worktree e branch") |
| Worktree | `/home/ciro/.cache/claude-hfi/-home-ciro-dev-prog-guildbox-refactor-0002-0009/oak` |
| Base commit (HEAD inicial) | `7cc473bd4e0a8a80f62454358914896fbd6b9199` ("docs: handoff R1 do Ciclo 1") |
| HEAD final | commit deste handoff (o anterior é `58030d7`; ver `git log`) |
| Executor | Claude (sessão de execução do Ciclo 2) |

### Atenção: worktree e branch

O pedido indicava `/home/ciro/dev/prog/guildbox-refactor-0002-0009`
(`feat/refactor-0002-0009`). Como no Ciclo 1 e na R1, esta sessão roda numa
worktree isolada criada pelo ambiente, que não permite trocar de diretório.
Ela partiu do HEAD da R1 (`7cc473b`, árvore limpa). `feat/refactor-0002-0009`
**não foi tocada**. O histórico é linear a partir de `7cc473b`; para levar o
Ciclo 2 até a branch dedicada basta, na worktree dela:

```bash
git merge --ff-only hfi/c6a842c1-af9f-4f9a-9ff0-947c1fa9a4cc/oak
```

(desde que ela já contenha a R1; senão, primeiro o fast-forward da R1).

### Ambiente local desta execução

- Bancos próprios `guildbox_oak_c2` (dev) e `guildbox_oak_c2_test` (testes),
  criados como cópia (`TEMPLATE`) dos `guildbox_oak_r1*` da R1, que estavam no
  head. Usados por variável de ambiente; o `.env` da worktree não mudou. Os
  bancos `guildbox_oak*`, `guildbox_oak_r1*` e de outras sessões não foram
  alterados.
- O banco de dev `guildbox_oak_c2` recebeu um usuário local `ciro@ciro.com`,
  a barbearia demo (`seed_barbershop_knowledge_demo.py`) e um Agent "Bia",
  só para os passos manuais dos scripts de debug.
- **Credencial:** o `.env` desta worktree tem `OLLAMA_API_KEY` vazia. As
  avaliações reais e o debug do planner usaram **só a `OLLAMA_API_KEY` de
  desenvolvimento** do `env.dev` documentado no handoff do Ciclo 1
  (`…/elm-env/env.dev`, `APP_ENV=development`), injetada no ambiente do
  processo por um wrapper fora do repositório; nunca escrita em arquivo
  versionado nem impressa. Nenhuma credencial ou dado de produção foi usado.
- `make local-*` executa dentro do container `api` do Docker de dev, que nesta
  máquina monta **outra** worktree; por isso os scripts rodaram pela venv
  desta worktree (mesmo código, mesmo comando interno).

## Escopo executado

- Specs concluídas: **0005**, **0006**, **0008** (gate quantitativo aprovado em
  3 execuções consecutivas) e **0009**.
- Specs parciais: nenhuma.
- Specs não iniciadas: nenhuma do ciclo.
- Emendas do guia aplicadas: **E3** (0006 direto sobre a 0005), **E5**
  (fallback final explícito depois do determinístico) e **E6** (limites e
  precedência terminal das ferramentas).

## Resultado por spec

| Spec | Status | Principais mudanças | Evidência |
|---|---|---|---|
| 0005 Prompt e contexto | concluída | `provider.chat(messages, response_format)`; `build_agent_messages` (system com plataforma, Funcionário e Ficha; histórico como turnos; evidência no último `user`; orçamentos 35/25/40 com `context_truncated:*`); `search_knowledge` único (políticas como evidência, documentos sempre, `retrieval_degraded`); modelo sempre escreve; FAQ literal só sem provedor; Perfil conta como evidência; `leak_check`; `prompt_characters`/`evidence_count`; avisos legíveis no Playground | 531 passed; CA-1..CA-15 no PLANO 0005 |
| 0006 Catálogo como consulta | concluída | `pg_trgm` + GIN; `catalog_lookup.lookup` tipado; `query_from_message`; índice e excerpt sem campos operacionais; bloco CATÁLOGO CONSULTADO; fallback tipado pt-BR (`format_price`); V2 lê o catálogo pelo `lookup`; `POST /ai/agents/{id}/catalog-lookup` | 561 passed; CA-1..CA-12 no PLANO 0006 |
| 0008 Roteador por inferência F1 | concluída, meta atingida | `planner.py` (contrato validado, fallback auditável, corte por confiança, prompt versionado), `AGENT_ROUTER=deterministic\|llm`, executor por rota, V2 com `scheduling_signal`, engine com consultas do planner, oferta de humano pelo planner, Playground pelo planner, `replies.py`, telemetria `origin=router`, `router_cases.json` (87), `evaluate_router.py`, `make local-eval-router` | 689 passed; CA-1..CA-15 no PLANO 0008; 3 execuções reais (abaixo) |
| 0009 Tools e limpeza | concluída | tools no provider; `tools.py` (5 ferramentas, E6); modo `tools` com fallback para `llm`; default `llm`; fallback E5; remoção do roteador determinístico, agenda V1, classificadores/embeddings/intents, respostas instantâneas, heurísticas de retrieval, regex da oferta de humano, `provider.complete`, tabela de templates; teste de arquitetura; avaliação nos dois modos | 618 passed; CA-1..CA-11 no PLANO 0009 |

## Commits

| Commit | Tarefa/spec | Descrição |
|---|---|---|
| `a287497` | 0005/T1 | provider.chat com mensagens e format |
| `6d74f13` | 0005/T2 | prompt em system/history/user com ficha da empresa |
| `fe3319f` | 0005/T3+T4 | busca unificada; modelo sempre escreve; FAQ literal só em fallback |
| `47e6a1d` | 0005/T5 | detecção de vazamento de instrução |
| `d36c499` | 0005/T6 | métricas de prompt no uso (migration `c5d1e2f3a4b5`) |
| `180439f` | 0005/T7 | persiste avisos de contexto (teste) |
| `c4748f8` | 0005/T8 | debug imprime fontes e system |
| `b11bda1` | 0005/T9 | avisos do playground legíveis |
| `8b8d829` | 0005/T10 | docs |
| `ab5137e` | 0006/T1 | trigram no catálogo (migration `d7e8f9a0b1c2`) |
| `f309d1c` | 0006/T2 | consulta estruturada de catálogo |
| `ea4625a` | 0006/T3 | interpretação de perguntas de catálogo |
| `af0a30f` | 0006/T4+T5 | catálogo consultado no prompt e no fallback; índice só descritivo |
| `8360eed` | 0006/T6 | catálogo da V2 via lookup |
| `349104f` | 0006/T7 | endpoint técnico de consulta de catálogo |
| `1fc0179` | 0006/T8 | docs |
| `03d9d93` | 0008/T1+T2 | contrato do planner e plan_turn com fallback auditável |
| `028b374` | 0008/T3 | variáveis do roteador |
| `21e2bd8` | 0008/T9 | telemetria do planner |
| `f6494d5` | 0008/T4 | respostas fixas em módulo único |
| `1353811` | 0008/T7 | engine com consultas do planner |
| `b1c471d` | 0008/T5 | roteamento por planner atrás de flag |
| `8d4b056` | 0008/T6 | sinais do planner na V2 |
| `2f003c9` | 0008/T8 | oferta de humano decidida pelo planner (teste) |
| `4e9f4cf` | 0008 (complemento) | playground pelo planner no modo llm |
| `a45d865` | 0008 (complemento) | avisos do roteador legíveis no playground |
| `26a2ce0` | 0008/T10 | casos versionados do roteador |
| `97e15c7` | 0008/T11 | avaliação do roteador |
| `d8fb219` | 0008/T12 | debug imprime decisão do planner |
| `381b416` | 0008 (autocorreção) | contrato JSON explícito no prompt e `AGENT_ROUTER_THINK` |
| `92ddc08` | 0008/T13 | docs + relatórios das 3 execuções |
| `e5bf673` | 0009/T1 | tools no provider |
| `6ea944a` | 0009/T2 + E6 | ferramentas com limites e precedência terminal |
| `00ad22c` | 0009/T3+T4 | modo tools e fallback para llm |
| `1035938` | 0009/T5 | roteador llm como padrão |
| `279902a` | 0009/E5 | fallback final explícito e seguro |
| `609a541` | 0009 (remoção 1) | remove o roteador determinístico |
| `deaba70` | 0009/T7 (remoção 2) | V2 como único motor conversacional |
| `7274319` | 0009/T6 (remoção 3) | remove camadas determinísticas de intenção |
| `f807fa8` | 0009/T8 (remoção 4) | remove heurísticas de roteamento e provider.complete |
| `db5de77` | 0009/T9 | remove tabela morta de templates (migration `e1f2a3b4c5d6`) |
| `7cb656a` | 0009/T10 | teste de arquitetura |
| `6155b33` | 0009 (CA-9) | avaliação no modo tools |
| `69ca389` | 0009 (autocorreção) | descrições das ferramentas com valores aceitos |
| `58030d7` | 0009/T11 | docs + relatórios das avaliações finais |
| (este) | Ciclo 2 | handoff |

## Migrations

| Revision | Depende de | Tipo | Objetivo | Teste |
|---|---|---|---|---|
| `c5d1e2f3a4b5` | `ba8b08f2edcc` | schema | `ai_usage_records.prompt_characters` e `evidence_count` (nullable) | `test_ai_usage.py`; downgrade/upgrade ensaiado |
| `d7e8f9a0b1c2` | `c5d1e2f3a4b5` | schema | `CREATE EXTENSION IF NOT EXISTS pg_trgm` + GIN `gin_trgm_ops` em `knowledge.name` e `catalog_items.category` (downgrade remove só os índices) | `test_schema_0006.py`; upgrade/downgrade/upgrade nos dois bancos |
| `e1f2a3b4c5d6` | `d7e8f9a0b1c2` | schema (drop) | remove `knowledge_onboarding_runs.template_id` (FK) e `knowledge_onboarding_templates` (0 linhas, 0 referências); downgrade recria vazios | `test_schema_0009.py`; downgrade/upgrade; `test_migration_0003/0004` percorrem a cadeia inteira |

Confirmar explicitamente:

- [x] nenhuma revision aplicada foi reescrita depois: cada revision nova tem
  exatamente 1 commit; `git diff --diff-filter=MD 7cc473b HEAD --
  backend/migrations/versions` vazio (nenhuma revision histórica alterada).
- [x] upgrade até head funciona: `guildbox_oak_c2` e `guildbox_oak_c2_test` em
  `e1f2a3b4c5d6 (head)`; cadeia linear (41 revisions).
- [x] `alembic check` está limpo: "No new upgrade operations detected." `pg_trgm`
  1.6 disponível no PostgreSQL da suíte (instalada pela migration).

## Autocorreções

| Problema encontrado | Causa raiz | Correção | Teste/evidência |
|---|---|---|---|
| Default `qwen3.5:4b` do roteador não existe no provedor de dev | catálogo do Ollama Cloud de dev (404); alguns modelos fora do plano (402) ou com limite de concorrência (429) | avaliação com `gpt-oss:120b` (alternativa prevista nos riscos da SPEC 0008); `.env.example` com o modelo medido; default do código mantido como na SPEC | probe registrado no PLANO 0008 |
| 27,6 % de `schema_violation` no planner | prompt pedia `service_text`/`date_text` sem dizer que ficam dentro de `scheduling_signal`; o provedor não impõe o `format` | contrato JSON explícito no prompt (`planner_prompt.txt`), valores exatos dos enums, exemplos que não são casos da avaliação; parser continua rejeitando campos extras (CA-1) | exploratória 1 → 4: 27,6 % → 0 % de fallback |
| Prompt do planner citava 3 frases da avaliação | exemplos de `clarify` escritos com casos reais | retirados; regras por categoria | `grep` no prompt vazio |
| p95 do planner no limite (2,43 s) | raciocínio padrão do gpt-oss | `AGENT_ROUTER_THINK=low` (opcional) | p95 ~1,4 s nas 3 execuções |
| "amanhã à tarde" virava manhã na V2 | `_extract_period` testava substring "manha" dentro de "amanha" e sobrescrevia o período do planner | regex com limite de palavra | RED 3 falhas → GREEN; E2E V2 com tarde |
| Modo tools 54 % | provedor não impõe schema das ferramentas; modelo inventava `reply`/`operation` e perguntava dados da agenda | descrições com valores aceitos; instruções do modo tools | 54 % → 85 % (`avaliacao/tools_antes_da_correcao.json` e `final_tools.json`) |
| `ollama_smoke.py` imprimia `AICompletion.strip()` | bug antigo | `answer.content.strip()` ao migrar para `chat` | lint/uso manual |
| Fixtures de teste incoerentes (empate de categoria, serviço sem `requires_scheduling`, contagem de usos com o planner) | dados de teste, não código | fixtures ajustadas para o comportamento definido pela SPEC | registrados nos PLANOs |

## Desvios dos PLANOs

| Spec/tarefa | Plano original | Implementado | Motivo |
|---|---|---|---|
| todas | uma branch por spec | linha única do ciclo, separação por commits | guia mestre §2/§6 |
| 0005/T3+T4, 0006/T4+T5, 0008/T1+T2, 0009/T3+T4 | commits separados | um commit cada par | o primeiro deixaria a suíte vermelha |
| 0005/T7, 0008/T3, 0008/T8 | RED antes do GREEN | RED não observável | comportamento entregue pela tarefa anterior; teste como guarda (registrado) |
| 0006/T6 (CA-8 x §5) | `lookup(only_available=True)` | `lookup` + filtros antigos (agendável, com duração, não indisponível) e dedupe por nome | cumprir "mesmo conjunto de antes" |
| 0008 | Playground não listado | Playground pelo planner (frontend traduz `router:*`) | Impacto da SPEC ("Playground exibe router:<rota>") |
| 0008 | fallback = determinístico com paridade | regex da oferta de humano reaplicada no fallback; diferença conhecida na ordem com a checagem de horário | CA-2 |
| 0009 | ordem T6 → T7 → T8 | determinístico → V1 → intenção → heurísticas → schema | ordem pedida no Ciclo 2 (substituto verde antes de cada remoção) |
| 0009/T5 | conftest com `llm` na T5 | conftest com `llm` no commit da remoção do determinístico | cada commit verde |
| 0009 | só "does not support tools" cai no `llm` | qualquer falha do provedor no modo tools cai no `llm` | contrato de fallback tools → llm |
| 0009/T10 | RED antes das remoções | teste depois; RED contra `279902a` (26 falhas) | registro honesto |
| 0009 | `make local-eval-router --mode tools` | `scripts/evaluate_router.py --mode tools` (equivale a `make local-eval-router ARGS='--mode tools'`) | sintaxe do make; container de dev monta outra worktree |

## Verificação

### Backend

| Comando | Resultado |
|---|---|
| `ruff check .` | All checks passed! |
| `pytest -q` (bancos `guildbox_oak_c2*`) | **618 passed**, 0 failed, 309,9 s |
| `alembic check` | No new upgrade operations detected; `alembic heads` = `e1f2a3b4c5d6 (head)` |

Evolução da suíte: 512 (baseline) → 531 (0005) → 561 (0006) → 689 (0008) →
618 (0009: testes da V1, dos classificadores e das respostas instantâneas
removidos com o código; cenários úteis reescritos contra a V2/planner).

### Frontend

| Comando | Resultado |
|---|---|
| `npm run lint` | saída 0; 0 erros, 2 avisos pré-existentes (react-refresh) |
| `npm test -- --run` | 22 arquivos, **79 passed** |
| `npm run build` | `✓ built` |

### Avaliações adicionais

Gate da 0008 (meta: convertidas ≥ 95 %, com estado ≥ 90 %, p95 ≤ 2,5 s,
fallback ≤ 3 %), commit `381b416`, árvore limpa no início, provider Ollama
Cloud de desenvolvimento, `AGENT_ROUTER_MODEL=gpt-oss:120b`,
`AGENT_ROUTER_THINK=low`, timeout 4 s, confiança mínima 0,55, histórico 6,
87 casos (50 convertidas, 36 com estado na métrica de estado):

| Execução | Horário | Convertidas | Com estado | Geral | p50 | p95 | Fallback | Meta |
|---|---|---|---|---|---|---|---|---|
| 1 | 18:41 | 96,0 % | 100 % | 97,7 % | 1.120 ms | 1.396 ms | 0,0 % | atingida |
| 2 | 18:43 | 96,0 % | 97,2 % | 96,6 % | 1.061 ms | 1.427 ms | 0,0 % | atingida |
| 3 | 18:44 | 96,0 % | 100 % | 97,7 % | 1.061 ms | 1.327 ms | 1,15 % | atingida |

Relatórios completos: `docs/planning/specs/0008-roteador-inferencia-f1/avaliacao/gate_run_{1,2,3}.json`.
Nenhum caso, esperado ou limite foi alterado para passar; execuções
exploratórias antes das correções não contam.

Avaliação final do Ciclo 2 (depois das remoções da 0009):

| Modo | Modelo | Convertidas | Com estado | p95 | Fallback |
|---|---|---|---|---|---|
| `llm` | gpt-oss:120b (think=low) | 100 % | 100 % | 1.434 ms | 0,0 % |
| `tools` | gpt-oss:120b | 86 % | 86,1 % | 1.741 ms | 0,0 % |

Relatórios: `docs/planning/specs/0009-roteador-tools-limpeza/avaliacao/`.

| Comando/cenário | Resultado |
|---|---|
| `skip`/`xfail` adicionados | 0 |
| Testes de rede real na suíte | 0 (rede bloqueada; planner fake autouse) |
| Isolamento multi-tenant | lookup de catálogo (Agent, Base, item, tenant), endpoint de catálogo (404), Playground (404), V2 pela decisão do planner, retrieval por Agent |
| E5 (fallback final) | `test_planner_failure_uses_safe_explicit_fallback[timeout\|provider_error\|invalid_json\|schema_violation]`, Playground e tools → llm → fallback |
| E6 (tools) | `test_agent_tools.py` (10) e `test_agent_runtime_tools.py` (7): limites, ferramenta inexistente, erro interno, argumentos inválidos, cache, precedência terminal, `open_scheduling`/`request_human` sem nova chamada, nunca dois agendamentos nem dois handoffs no turno |
| CA-10 (linhas) | `backend/app` na 0009: −3.556 / +750 (líquido −2.806) |

## Arquitetura final

```text
mensagem → pipeline (canal, horário, conversa) → run_agent_turn
  guardrails pré: vazia → resposta fixa; HUMAN_PATTERNS → handoff
  AGENT_ROUTER=llm (padrão): plan_turn (JSON validado, histórico, estado)
      falha → PLANNER_FAILURE_MESSAGE (sem modelo, sem agenda)
      rota → human | human_offer_reply | social | clarify
             | scheduling (V2 + scheduling_signal) | catalog | answer
  AGENT_ROUTER=tools (opt-in): modelo principal + 5 ferramentas (E6)
      sem tools / falha do provedor → llm no mesmo turno
  answer/catalog → engine: search_knowledge + lookup → build_agent_messages
      → provider.chat → validator (leak_check, oferta de humano)
      sem provedor → FAQ literal → itens do catálogo → humano
```

## Fallback final (comportamento)

- Planner (timeout, HTTP/provedor, JSON inválido, schema inválido):
  `PLANNER_FAILURE_MESSAGE` ("Desculpe, tive um problema para entender sua
  mensagem agora. Pode escrever de novo com outras palavras? Se preferir, é só
  dizer "quero falar com um atendente"."). Conversa não vai para humano
  sozinha; o caminho indicado funciona com o planner fora.
- Modo tools: falha do provedor ou modelo sem tools → `llm`; rodadas
  esgotadas → texto disponível ou oferta de humano.
- Modelo principal fora: FAQ forte literal → itens do catálogo → `SAFE_FALLBACK`
  com handoff.

## Código legado removido

Roteador determinístico (caminho do runtime); `agent_runtime/{intents,
intent_classifier,intent_embeddings,human_offer}.py`; `ai/instant_responses.py`;
agenda V1 (`scheduling/{policy,parser,extractor,resolver,conversation,
responses,drafts,confirmation,core,types}.py`, `AppointmentCapability`,
`appointment_capability_for_settings`, `SCHEDULING_ENGINE_VERSION`,
`APPOINTMENT_EXTRACTOR_*`); detectores da V2; heurísticas de retrieval e
boosts institucionais/preço; regex da oferta de humano no pipeline;
`provider.complete`/`_CHAT_SYSTEM_MESSAGE`; `build_intent_provider`,
`build_appointment_extractor_provider`; `INTENT_*`; avaliação de intenções
(`intent_cases_50.json`, `evaluate_intents.py`, `local-eval-intents`);
`build_agent_context`/`build_playground_context`, `_direct_faq_answer`,
`_catalog_price_line`, `_excerpt_field`, `_format_service_price`, `_price`
(retrieval/structured_indexing); tabela `knowledge_onboarding_templates`.

## Riscos e pendências

- **Modelo do roteador**: o default de código `qwen3.5:4b` (SPEC) não existe
  no Ollama Cloud de dev. O `.env.example` traz `gpt-oss:120b` +
  `AGENT_ROUTER_THINK=low` (configuração medida). Ambientes que herdarem o
  default do código cairão sempre no fallback E5. Decidir o default oficial
  antes de produção.
- **`SCHEDULING_AGENT_V2_MODEL`** também tem default `qwen3.5:4b`; sem modelo
  válido, a V2 usa a decisão determinística segura (funciona, com menos
  naturalidade). Fora do escopo da 0009.
- **Modo tools** mede 85-86 %, abaixo do planner; continua opt-in.
- **Latência somada** no modo `llm`: planner (~1,1 s p50) + modelo principal.
  Medida no planner, não ponta a ponta.
- **Provedor não impõe schemas** (`format`/tools) para o gpt-oss no Ollama
  Cloud: a robustez vem do prompt e da validação estrita (fallback E5).
- **`appointment_drafts`** fica órfã no schema até spec da agenda.
- **`query_from_message`** (0006) continua no código como apoio da rota
  `catalog` sem `catalog_query` e do debug; não estava na tabela de remoções.
- O worker/Redis do Docker de dev segue quebrado (observado no Ciclo 1; não
  tocado).

## Dívida técnica

- `intent_clarification_required` continua como código de aviso (nome
  histórico) para não quebrar telemetria/frontend.
- Avaliação do modo tools mede a escolha de ferramenta, não a resposta final.
- O fallback E5 não diferencia falhas repetidas (sem contador por conversa).

## Impacto em dados e schema

- `ai_usage_records`: +2 colunas nullable; novos registros `origin=router`.
- Extensão `pg_trgm` e 2 índices GIN.
- Drop de `knowledge_onboarding_templates` e `knowledge_onboarding_runs.template_id`
  (sem dados no banco de dev; templates vêm do JSON).
- Índice estruturado de catálogo passa a ter texto só descritivo (preço sai da
  tabela); Bases já indexadas regeram o texto na próxima reindexação.
- Nenhum dado de produção lido ou alterado.

## Rollback/reversão local

- **Schema**: `cd backend && ./.venv/bin/alembic downgrade ba8b08f2edcc` volta
  ao head do Ciclo 1 (recria a tabela de templates vazia, remove índices
  trigram e as colunas de métrica).
- **Código**: a branch parte linearmente de `7cc473b`; `git reset --hard
  7cc473b` nesta branch (ou apagá-la) descarta o ciclo. Por spec:
  `92ddc08` = fim da 0008 (determinístico ainda presente, padrão
  `deterministic`); `1fc0179` = fim da 0006; `8b8d829` = fim da 0005.
- **Configuração**: `AGENT_ROUTER=llm` é o único caminho após a 0009; para
  voltar ao roteador determinístico é preciso o código até `92ddc08`.
- **Ambiente**: `DROP DATABASE guildbox_oak_c2; DROP DATABASE
  guildbox_oak_c2_test;` e remover `oak-c2.env`/`oak-tools/` em
  `/home/ciro/.cache/claude-hfi/-home-ciro-dev-prog-guildbox-refactor-0002-0009/`.

## Estado Git final

```text
$ git status --short --branch
## hfi/c6a842c1-af9f-4f9a-9ff0-947c1fa9a4cc/oak
(árvore limpa após o commit deste handoff)

$ git log --oneline --decorate -5
<este handoff> docs: handoff do Ciclo 2 (IA e roteador)
58030d7 docs: roteador por inferência fase 2
69ca389 fix(runtime): descrições das ferramentas com valores aceitos e quando chamar
6155b33 feat(scripts): avaliação do roteador no modo tools
7cb656a test: arquitetura sem roteador determinístico
```

A lista completa dos 46 commits do ciclo está em "Commits".

Confirmar:

- [x] NO MERGE em `main`: `main` não foi tocada.
- [x] NO PUSH: nenhum `git push`.
- [x] NO DEPLOY: nenhum deploy, imagem ou Compose de produção.
- [x] NO alteração em produção: nenhum acesso a ambiente ou dado de produção.
- [x] `git diff --check` sem achados; working tree limpo após o commit deste
  handoff. Ignorados pelo Git: `backend/.env`, `backend/.venv`,
  `frontend/node_modules`, `frontend/dist`.

## Próximo ponto de retomada

- Próxima etapa: **revisão final independente** do diff
  `main...feat/refactor-0002-0009` (depois do fast-forward desta branch),
  das 7 migrations dos dois ciclos e dos dois handoffs. Sem merge automático.
- Pré-condições: decidir o default de `AGENT_ROUTER_MODEL` e de
  `SCHEDULING_AGENT_V2_MODEL` para o provedor real; bancos em `e1f2a3b4c5d6`.
- Comando/teste inicial:

```bash
cd backend && ./.venv/bin/ruff check . && ./.venv/bin/pytest -q && ./.venv/bin/alembic check
cd ../frontend && npm run lint && npm test -- --run && npm run build
cd ../backend && python scripts/evaluate_router.py --json --check   # com provedor de dev
```

## Parecer formal

`CYCLE2_GREEN_READY_FOR_INDEPENDENT_FINAL_REVIEW_NO_MERGE`

---

## R2 — Estabilização pós-revisão independente final

| Campo | Valor |
|---|---|
| Data | 2026-10-27 |
| Branch | `hfi/6c709854-d156-402c-a97c-e8b818823e7f/oak` (worktree isolada do ambiente; mesmo HEAD de partida de `feat/refactor-0002-0009`, que **não foi tocada**) |
| Worktree | `/home/ciro/.cache/claude-hfi/-home-ciro-dev-prog-guildbox-refactor-0002-0009/oak` |
| Base (HEAD inicial) | `d15dee7` ("docs: handoff do Ciclo 2 (IA e roteador)"), árvore limpa |
| HEAD final | commit desta seção (o anterior é `adc4257`; ver `git log`) |
| Bancos | `guildbox_oak_r2` / `guildbox_oak_r2_test`, criados por `TEMPLATE` de `guildbox_oak_c2*` (em `e1f2a3b4c5d6`); URLs em `oak-r2.env`, fora do repositório |

Para levar à branch dedicada: `git merge --ff-only hfi/6c709854-d156-402c-a97c-e8b818823e7f/oak`
na worktree de `feat/refactor-0002-0009` (histórico linear a partir de `d15dee7`).

**Incidente de ambiente (sem impacto no código):** a primeira medição da
baseline usou o `.env` da worktree, que aponta para `guildbox_oak`/
`guildbox_oak_test` (banco de uma sessão anterior desta worktree, em revisão
`0007a1b2c3d4` desconhecida aqui). `alembic check` falhou e a suíte foi
interrompida em segundos; o único efeito possível é o `TRUNCATE companies
CASCADE` que a suíte faz a cada teste em `guildbox_oak_test` (banco de teste).
Daí em diante tudo rodou nos bancos `guildbox_oak_r2*`.

### Baseline (antes de qualquer alteração)

| Item | Resultado |
|---|---|
| HEAD / status | `d15dee7`, árvore limpa |
| `git diff --check` (árvore) | limpo |
| `git diff --check main...HEAD` | 2 achados: `README.md:60` e `backend/tests/test_agent_replies.py:39` (linha em branco no fim) |
| Alembic | `e1f2a3b4c5d6 (head)`; `alembic check` limpo |
| Ruff | All checks passed |
| Backend | **618 passed** com o `.env` desta worktree (sem `AGENT_ROUTER_*`); **617 passed / 1 failed** reproduzido com `AGENT_ROUTER_MODEL=gpt-oss:120b` no ambiente, como na revisão |
| Frontend | lint 0 erros (2 avisos pré-existentes), 79/79, build OK |

A diferença 618 x 617/1 da revisão é exatamente o R2-F1: depende de o `.env`
local ter ou não `AGENT_ROUTER_MODEL`.

### R2-F1 — testes dependiam do `.env`

- **Causa raiz:** o `conftest` faz `load_dotenv(.env)` e só sobrescreve as
  variáveis de `PINNED_TEST_ENVIRONMENT`; `AGENT_ROUTER_MODEL` (e provider,
  timeout, confiança, histórico, rodadas) não estava fixado. Como
  `Settings(_env_file=None)` ainda lê `os.environ`, o modelo de dev vazava até
  para o teste do default da classe.
- **Correção:** `PINNED_TEST_ENVIRONMENT` fixa **todo** campo `agent_router*` no
  default lido da própria classe `Settings` (não duplicado em literal; os 4
  que já estavam fixados tinham exatamente esses valores). O teste do default
  não mudou e o default de produção (`qwen3.5:4b`) também não.
- **RED → GREEN:** `test_every_router_setting_is_pinned_to_the_class_default`
  (RED em qualquer ambiente: `agent_router_provider` não fixado) e o teste da
  revisão, RED com `AGENT_ROUTER_MODEL=gpt-oss:120b` → GREEN com
  `AGENT_ROUTER_MODEL=gpt-oss:120b AGENT_ROUTER_TIMEOUT_SECONDS=9
  AGENT_ROUTER_THINK=low AGENT_ROUTER_MAX_TOOL_ROUNDS=4` no ambiente.
- **Prova de determinismo:** suíte completa com **todas as 86 variáveis do
  `.env.example`** (exceto `DATABASE_URL*`) carregadas por `python-dotenv` no
  ambiente (`AGENT_ROUTER_MODEL=gpt-oss:120b`, `THINK=low`, `TIMEOUT=4`):
  **623 passed, 0 failed** (estado do código após F4).
- **Provider real:** continua bloqueado (`block_provider_network`, planner fake
  autouse; `test_unmocked_provider_call_fails_fast` verde).

### R2-F2 — modo tools aceitava fato sem evidência

- **Causa raiz:** `_tools_final_answer` chamava `validate_answer(has_evidence=True)`
  sempre, inclusive sem ferramenta e com `toolbox.sources` vazio. "O corte custa
  R$ 999,00." era entregue sem fonte nem aviso.
- **Correção (contrato de resposta final, sem roteador determinístico):**
  - texto livre do modelo só vale com evidência de ferramenta no turno
    (`has_evidence = bool(toolbox.sources)`); ferramenta que não trouxe nada não
    conta;
  - resposta direta sem ferramenta continua válida (SPEC 0009 CA-4) pelo
    contrato `[DIRETA:<tipo>]` (`greeting`, `thanks`, `farewell`,
    `acknowledgement`, `identity`, `clarification_request`, `clarify`): o
    runtime **descarta o texto do modelo** e responde o texto fixo do tipo
    (`replies.social_reply` / `CLARIFICATION_MESSAGE`), igual às rotas
    `social`/`clarify` do modo `llm`. Assim nenhum fato sem evidência chega ao
    cliente nem se o modelo etiquetar errado. Aviso `tools_direct:<tipo>`;
  - sem etiqueta nem evidência → `HUMAN_OFFER_FALLBACK` (oferta de humano) com
    `tools_no_evidence` + `human_offer_pending`;
  - `_TOOLS_INSTRUCTIONS`: qualquer informação sobre a empresa vai por
    `search_knowledge` (o Perfil é fonte dela) e a resposta direta usa a
    etiqueta;
  - ferramentas terminais, limites E6 e fallback tools → llm inalterados.
- **RED → GREEN** (`test_agent_runtime_tools.py`; 8 RED confirmados, entre eles
  o cenário da revisão aceito como "O corte custa R$ 999,00."):
  1. saudação direta sem ferramenta → texto fixo, sem fallback;
  2. agradecimento direto → texto fixo;
  3. preço inventado sem ferramenta → oferta de humano, sem "999";
  4. informação institucional sem ferramenta → oferta de humano;
  5. `lookup_catalog` → resposta com preço e fonte (teste existente CA-2);
  6. `search_knowledge` com fonte → resposta do modelo com fonte;
  7. `search_knowledge`/`lookup_catalog` sem resultado → oferta de humano
     (`tools_no_evidence`);
  8. terminais: testes existentes de `open_scheduling`/`request_human` e
     `test_agent_tools.py` inalterados e verdes;
  - extra: etiqueta social com fato embutido → só o texto fixo; ambígua →
    esclarecimento fixo; etiqueta no fim do texto aceita (`adc4257`).
- **Teste reescrito:** `test_tools_mode_direct_answer_without_tools_is_valid`
  esperava o texto livre do modelo ("Olá! Como posso ajudar?") sem etiqueta;
  é exatamente o comportamento corrigido. Virou
  `test_tools_mode_direct_social_answer_without_tools_is_valid[greeting|thanks]`
  com a mesma asserção de "sem fallback de roteador" e o texto fixo.
- **Medição real do contrato** (gpt-oss:120b, 15 casos `social`/`clarify` do
  `router_cases.json`, script de sonda fora do repositório; relatórios
  `0009-*/avaliacao/r2_direct_probe_{1,2}.json`): respostas diretas com
  etiqueta válida 11/12 e 9/11 (20/23 ≈ 87 %). A amostra 1 tinha a etiqueta no
  fim (corrigido em `adc4257`). Na amostra 1 o modelo escreveria "Temos
  disponibilidade sim" para "Tem vaga amanhã?" sem consultar a agenda: com o
  contrato, sai o esclarecimento fixo.

### R2-F3 — `query_from_message` no runtime final

- **Causa raiz:** `_catalog_query` caía em `catalog_lookup.query_from_message`
  (regex transitória da 0006) quando o planner mandava `catalog` sem
  `catalog_query`.
- **Correção:** `runtime.catalog_query_from_decision(decision)` usa só o
  payload do planner; sem payload → consulta neutra
  `CatalogLookupQuery(text=None)` (SPEC 0006 §1: "sem `text` e sem filtros →
  lista por nome, limitada"), sem reinterpretar a mensagem. A função
  `query_from_message` e suas constantes/regex foram **removidas** de
  `catalog_lookup.py`; `scripts/debug_agent_message.py` passou a mostrar o
  catálogo da `catalog_query` do planner (e a falha do planner como fallback
  E5, não mais "roteador determinístico"). `catalog_terms` continua (dica de
  vocabulário do planner, não interpreta mensagem).
- **Testes removidos com o código:** `test_query_from_message_cases` (12
  casos), `..._uses_catalog_terms_as_signal`, `..._keeps_accents_in_text`; o
  monkeypatch de guarda em `test_ai_playground.py` virou
  `assert not hasattr(catalog_lookup, "query_from_message")`.
- **RED → GREEN** (`test_agent_runtime_router.py`): payload exato
  (`text/kind/category/max_price/min_price/sort`); `catalog` sem payload com
  "qual o serviço de barba mais barato até 40 reais?" → RED (a regex extraía
  `text=barba, kind=service, max_price=40, sort=price_asc`) → GREEN com
  consulta neutra; follow-up "e o corte?" resolvido pelo planner com histórico;
  consulta neutra não traz item de outra Company. Arquitetura:
  `query_from_message`/`_PRICE_TERMS`/`runtime._catalog_query` ausentes e
  nenhum `query_from_message` em `app/` ou `scripts/`.

### R2-F4 — prazo real do planner

- **Causa raiz:** `AGENT_ROUTER_TIMEOUT_SECONDS` só chegava ao `httpx`, cujo
  timeout vale por fase (conexão, cada leitura...). Uma resposta lenta que não
  estoura nenhuma fase isolada passava do valor nominal e virava decisão
  válida.
- **Correção:** `planner._chat_with_deadline`: a chamada ao provedor roda numa
  thread daemon e o turno espera no máximo `AGENT_ROUTER_TIMEOUT_SECONDS`;
  excedeu → `PlannerDeadlineExceeded` → `error_code=timeout`, fallback E5,
  `ai_usage_records(origin=router).failure_code=timeout` com a duração medida.
  Erros do provedor e respostas rápidas seguem iguais. O timeout do modelo
  principal não mudou.
- **Limite documentado:** Python não interrompe a thread; o resultado tardio é
  descartado e a thread termina pelo timeout por fase do próprio cliente
  (cada fase ≤ o mesmo valor). O turno nunca espera além do prazo.
- **RED → GREEN:** `OllamaProvider` real com transporte lento (3 s) e prazo
  0,5 s: RED devolvia decisão válida com `latency_ms=3003` → GREEN `timeout` em
  < 1,5 s. No runtime: planner lento → `PLANNER_FAILURE_MESSAGE`,
  `router_fallback:timeout`, modelo principal e agenda não chamados, registro
  `timeout` e turno < 2 s.

### R2-H1 — `git diff --check`

Linhas em branco no fim de `backend/tests/test_agent_replies.py` e
`README.md` (o segundo também aparecia em `main...HEAD`), e uma que a própria
R2-F3 tinha introduzido em `catalog_lookup.py`: removidas (`837e00e`).
`git diff --check main...HEAD` e `git diff --check` limpos.

### Commits da R2

| Commit | Item | Descrição |
|---|---|---|
| `3138b64` | R2-F1 | fixa todo `AGENT_ROUTER_*` no default da classe |
| `e7d90a6` | R2-F2 | modo tools não aceita fato sem evidência |
| `82debdb` | R2-F3 | rota catalog só pelo payload do planner; remove `query_from_message` |
| `636627a` | R2-F4 | prazo total do planner |
| `837e00e` | R2-H1 | linhas em branco no fim dos arquivos |
| `adc4257` | R2-F2 | etiqueta `[DIRETA]` em qualquer posição (achado da medição real) |
| (este) | R2 | docs (TECNICO, KNOWLEDGE, MAPA, HISTORY), relatórios e esta seção |

Arquivos de código alterados: `backend/app/agent_runtime/{runtime,planner}.py`,
`backend/app/knowledge/catalog_lookup.py`, `backend/scripts/debug_agent_message.py`;
testes: `conftest.py`, `test_conftest_isolation.py`, `test_agent_runtime_tools.py`,
`test_agent_runtime_router.py`, `test_agent_planner.py`, `test_catalog_lookup.py`,
`test_ai_playground.py`, `test_architecture_cleanup.py`, `test_agent_replies.py`.
`validator.py`, `tools.py` e `provider.py` não precisaram mudar.

### Verificação final (código em `adc4257`)

| Comando | Resultado |
|---|---|
| Regressão focada (provider, router, tools, agent_tools, playground, catalog_lookup, arquitetura, planner, isolamento, V2 ×3, catalog_knowledge, eval script, router_cases, pipeline, usage) | **308 passed** (antes de `adc4257`); tools + agent_tools após `adc4257`: 26 passed |
| `ruff check .` | All checks passed! |
| `pytest -q` | **624 passed, 0 failed** (274 s) |
| `pytest -q` com `.env.example` no ambiente | 623 passed, 0 failed (antes do teste extra de `adc4257`) |
| `alembic check` / `heads` | No new upgrade operations detected / `e1f2a3b4c5d6 (head)` |
| `npm run lint` | 0 erros, 2 avisos pré-existentes |
| `npm test -- --run` | 22 arquivos, **79 passed** |
| `npm run build` | ✓ built |
| `git diff --check` / `main...HEAD` | limpos |
| Migrations | nenhuma nova; `git diff d15dee7 HEAD -- backend/migrations` vazio; nenhuma revision histórica alterada |
| `skip`/`xfail` adicionados | 0 |

Contagem: 618 → 624 (+1 F1, +9 F2 incluindo `adc4257`, +4 F3 runtime,
−14 casos de `query_from_message`, +3 arquitetura, +3 F4).

### Avaliações repetidas

Provider Ollama Cloud de **desenvolvimento** (`OLLAMA_API_KEY` do `env.dev` com
`APP_ENV=development`, injetada no processo por wrapper fora do repositório,
nunca impressa), `AGENT_ROUTER_MODEL=gpt-oss:120b`, `AGENT_ROUTER_THINK=low`,
timeout 4 s, confiança 0,55, histórico 6, 87 casos; mesmo comando interno de
`make local-eval-router` (o container de dev monta outra worktree). Nenhum
caso, esperado ou limite alterado. Relatórios em
`docs/planning/specs/0009-roteador-tools-limpeza/avaliacao/r2_*.json`.

| Modo | Execução | Convertidas | Com estado | Geral | p50 | p95 | Fallback | Meta 0008 |
|---|---|---|---|---|---|---|---|---|
| `llm` | 1 | 98,0 % | 97,2 % | 97,7 % | 1.022 ms | 1.331 ms | 0,0 % | atingida |
| `llm` | 2 | 100 % | 100 % | 100 % | 945 ms | 1.230 ms | 0,0 % | atingida |
| `llm` | 3 | 100 % | 100 % | 100 % | 1.010 ms | 1.331 ms | 0,0 % | atingida |
| `tools` | 1 | 88,0 % | 86,1 % | 87,4 % | 955 ms | 1.866 ms | 0,0 % | (opt-in) |

`llm` segue acima do gate nas três execuções (antes da R2: 100 %/100 %, p95
1.434 ms). `tools` sem regressão frente ao Ciclo 2 (86 %/86,1 %, p95 1.741 ms);
`institutional` 75 % → 100 %, `ambiguous` 20 % → 40 %; mede só a escolha de
ferramenta.

### Riscos restantes

- **Modo tools x contrato `[DIRETA]`:** ≈ 13 % das respostas diretas reais
  vieram sem etiqueta e caem na oferta de humano (seguro, porém pior para
  saudação). Modo continua opt-in; o eval não mede a resposta final.
- **Ficha no modo tools:** a Ficha no `system` não conta como evidência; fato
  institucional exige `search_knowledge` (que traz o Perfil). Mais estrito que
  o modo `llm`, onde o Perfil conta como evidência (0005).
- **Thread do planner após o prazo:** termina pelo timeout por fase do httpx;
  em ataque de "resposta gotejada" poderia viver mais que o prazo (sem afetar o
  turno).
- **Pendência de release/configuração (não é workaround da R2):** default de
  código `AGENT_ROUTER_MODEL=qwen3.5:4b` x configuração medida `gpt-oss:120b`;
  decidir antes de produção (idem `SCHEDULING_AGENT_V2_MODEL`).
- Demais riscos do Ciclo 2 inalterados.

### Restrições

- [x] NO MERGE em `main`; [x] NO PUSH; [x] NO DEPLOY; [x] NO produção; nenhuma
  credencial ou dado de produção; sem rebase; nada fora dos findings além das
  docs que ficaram incorretas.
- Ciclo 1 (publicação atômica do onboarding, `content_version`, `primary +
  archived`) não foi tocado.

### Parecer R2

`0002_0009_FINAL_R2_GREEN_READY_FOR_INDEPENDENT_RE_REVIEW_NO_MERGE`

## Checkpoint de pausa — re-revisão independente R2-F1..F4 (2026-10-31)

Este checkpoint **substitui o ponto de retomada da revisão final**, sem apagar o
histórico da R2 acima. O usuário pediu pausa assim que o ciclo independente mais
próximo fosse fechado.

### Ciclo executado

Revisor e executor foram mantidos independentes e usaram
`chatgpt-web/gpt-6-sol` com `model_reasoning_effort=high`. O mesmo revisor foi
retomado em todas as revalidações.

1. **Revisão independente focal R2-F1..F4**
   - F1 GREEN.
   - F3 GREEN.
   - F4 GREEN.
   - F2 encontrou **P1**: `bool(toolbox.sources)` provava apenas que existia
     alguma fonte, não que a fonte sustentava a afirmação do modelo.
2. **Correção independente F2**
   - adicionada validação determinística do suporte da resposta pelas fontes do
     próprio turno;
   - fato sem suporte cai em `HUMAN_OFFER_FALLBACK`;
   - `[DIRETA:<tipo>]` continua descartando o texto factual do modelo e
     devolvendo resposta fixa.
3. **Primeira revalidação**
   - bloqueio de invenções confirmado;
   - novo **P1 residual**: o grounding estava conservador demais e rejeitava
     respostas legítimas com FAQ real no formato `Pergunta:/Resposta:` e
     preço parcial correto de catálogo.
4. **Correção residual F2**
   - FAQ real: somente o conteúdo após `Resposta:` pode sustentar afirmação; a
     pergunta não conta como evidência;
   - catálogo: preço fixo pode ser afirmado isoladamente mesmo quando a fonte
     também contém duração; preço/duração alterados continuam rejeitados.
5. **Re-revisão final pelo mesmo revisor**
   - F1 GREEN.
   - F2 GREEN.
   - F3 GREEN.
   - F4 GREEN.
   - **PARECER GLOBAL: `GREEN_FOR_PAUSE`.**

### Evidência do checkpoint

- Executor após a correção residual:
  - **17 testes unitários focados sem DB: PASS**;
  - Ruff: PASS;
  - `git diff --check`: PASS.
- Revisor final:
  - **14 testes de grounding: PASS**;
  - **6 testes de isolamento: PASS**;
  - **11 reproduções independentes: PASS**;
  - Ruff: PASS;
  - `git diff --check`: PASS.
- Casos revalidados incluem:
  - FAQ real permite `Aceitamos Pix.`;
  - pergunta do FAQ não sustenta fato;
  - preço parcial e preço+duração corretos são aceitos;
  - preço/duração alterados são rejeitados;
  - fonte sobre Pix não autoriza endereço/preço/duração inventados;
  - `[DIRETA:greeting]` e `[DIRETA:clarify]` permanecem textos fixos.

### Limitação conhecida

O PostgreSQL de teste em `127.0.0.1:5434` respondeu **no response** durante
esta rodada. Por isso, testes de integração dependentes do banco **não foram
executados**. O revisor tratou isso como limitação de ambiente, não como finding
de código.

### Estado Git no momento da pausa

- worktree: `/home/ciro/dev/prog/guildbox-refactor-0002-0009`;
- branch: `feat/refactor-0002-0009`;
- HEAD: `955ae35`;
- alterações da correção final ainda **locais e sem commit**:
  - `backend/app/agent_runtime/runtime.py`;
  - `backend/app/ai/validator.py`;
  - `backend/tests/test_agent_runtime_tools.py`;
  - `backend/tests/test_agent_runtime_grounding.py` (novo).

### Ponto exato para retomar

Ao retomar esta frente:

1. confirmar `git status`, branch e HEAD acima;
2. tornar o PostgreSQL de teste acessível e rodar os testes de integração
   proporcionais de F2/tools;
3. se a integração permanecer GREEN, decidir separadamente como registrar as
   alterações locais (commit) e se haverá integração da branch;
4. **não** iniciar merge, push, deploy ou produção sem autorização específica.

Este checkpoint encerra apenas a rodada independente focal R2-F1..F4 e deixa a
frente **pausada** para retomada a partir da validação de integração.
