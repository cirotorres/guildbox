# GuildBox — Quadro de specs

Acompanha o ciclo de cada spec. Processo e regras em [README.md](README.md).
Atualizar sempre que uma spec mudar de status.

**Atualização:** 2026-10-27

## Momento atual

- **Operação em curso:** refatoração 0002–0009 em dois ciclos numa única
  branch isolada, `feat/refactor-0002-0009`, sem merge em `main`
  ([guia mestre](EXECUCAO_REFATORACAO_0002_0009.md)). Ciclo 1: 0002 → 0003 →
  0004 → 0007; Ciclo 2: 0005 → 0006 → 0008 → 0009.
- **Ciclo 1 concluído (2026-10-27):** `CYCLE1_GREEN_READY_FOR_CYCLE2`;
  evidências em [handoffs/CYCLE1_FOUNDATION_HANDOFF.md](handoffs/CYCLE1_FOUNDATION_HANDOFF.md).
- **Ciclo 2 concluído (2026-10-27):** 0005, 0006, 0008 (gate aprovado em 3
  execuções) e 0009 verdes; evidências em
  [handoffs/CYCLE2_AI_ROUTER_HANDOFF.md](handoffs/CYCLE2_AI_ROUTER_HANDOFF.md).
- **Análise concluída:** [0001 — Conhecimento, RAG e roteamento por
  inferência](specs/0001-conhecimento-rag-roteamento/SPEC.md), aprovada em
  2026-10-09 com a observação da D3 (refinamento por Agent fica no Agent) e
  fatiada nas specs 0002 a 0009, todas com `SPEC.md` aprovada e `PLANO.md`
  escrito; a ordem de execução está abaixo.
- **Specs formais anteriores:** nenhuma. Até aqui o planejamento vivia em
  `ROADMAP.md`, `STATE.md` e nos documentos de funcionalidade.
- **Baseline do backend:** **verde** desde 2026-10-27 (spec 0002, na branch
  de refatoração): `pytest -q` com 380 aprovados e 0 falhas, igual com o
  `.env` do exemplo e o de desenvolvimento; `ruff check .` sem avisos;
  `alembic check` limpo em `b6a4f8d2c913`. Antes: 348 aprovados, 26
  reprovados, 9 avisos. Detalhe em
  [../backend/TECNICO.md](../backend/TECNICO.md#estado-da-suíte-e-do-lint).

## Antes da primeira spec

Pendências de repositório, sem spec:

- [ ] levar o conteúdo de `feat/fixes` para `main` (sete commits de produto
      nunca integrados) e encerrar essa branch;
- [ ] registrar em commit a documentação de `docs/backend/` e `docs/planning/`;
- [ ] apagar branches locais de sessão sem uso.

## Em andamento

| Nº | Spec | Status | Branch | Início |
|---|---|---|---|---|
| 0002 | [Baseline verde](specs/0002-baseline-verde/SPEC.md) | verde na branch de refatoração; aguarda revisão final (sem merge) | `feat/refactor-0002-0009` | 2026-10-27 |
| 0003 | [Perfil da Empresa, políticas e comportamento do Agent](specs/0003-perfil-empresa-destinos/SPEC.md) | verde na branch de refatoração; aguarda revisão final (sem merge) | `feat/refactor-0002-0009` | 2026-10-27 |
| 0004 | [Onboarding dividido](specs/0004-onboarding-dividido/SPEC.md) | verde na branch de refatoração; aguarda revisão final (sem merge) | `feat/refactor-0002-0009` | 2026-10-27 |
| 0005 | [Prompt e contexto](specs/0005-prompt-e-contexto/SPEC.md) | verde na branch de refatoração; aguarda revisão final (sem merge) | `feat/refactor-0002-0009` | 2026-10-27 |
| 0006 | [Catálogo como consulta](specs/0006-catalogo-consulta/SPEC.md) | verde na branch de refatoração; aguarda revisão final (sem merge) | `feat/refactor-0002-0009` | 2026-10-27 |
| 0007 | [Pipeline do novato](specs/0007-pipeline-novato/SPEC.md) | verde na branch de refatoração; aguarda revisão final (sem merge) | `feat/refactor-0002-0009` | 2026-10-27 |
| 0008 | [Roteador por inferência, fase 1](specs/0008-roteador-inferencia-f1/SPEC.md) | verde na branch de refatoração; meta de avaliação atingida (3 execuções); aguarda revisão final (sem merge) | `feat/refactor-0002-0009` | 2026-10-27 |
| 0009 | [Roteador por inferência, fase 2 e limpeza](specs/0009-roteador-tools-limpeza/SPEC.md) | verde na branch de refatoração; aguarda revisão final (sem merge) | `feat/refactor-0002-0009` | 2026-10-27 |

Ordem de execução (uma em implementação por vez, regra 1 do README):
0002 → 0003 → 0005 → 0006 → 0004 → 0007 → 0008 → 0009. 0005 e 0006 só
dependem da 0003, e 0004/0007 só de 0003/0004; a ordem entre esses dois
grupos pode ser trocada, nunca executada em paralelo.

## Fila de candidatas

Ainda sem número e sem pasta: o número é atribuído quando o brainstorm começa.
A ordem segue a fase do ROADMAP; a primeira linha é pré-requisito das demais.

| Ordem | Candidata | Origem | Fase do ROADMAP |
|---|---|---|---|
| 2 | Agenda S4.2: reoferta quando o horário fica indisponível, preview no Playground sem persistir, profissional por nome (inclui a lacuna da V1 registrada na 0002: sem horários ofertados, "pode ser com a Ana" vira assunto paralelo), períodos naturais, testes de conversa simulada da V2 e validação E2E Instagram/Zernio | [SCHEDULING.md](../features/SCHEDULING.md), [SCHEDULING_AGENT_V2.md](../features/SCHEDULING_AGENT_V2.md) | Agora |
| 3 | Edição item a item do preview do onboarding com diff contra a Base (K4 item 10) | ROADMAP K4; fora do escopo da 0004 | Depois da 0007 |
| 5 | Drainer periódico do outbox e alerta de dead-letter | [TECNICO.md](../backend/TECNICO.md#dívidas-e-inconsistências-observadas), ROADMAP | Depois do S4 |
| 6 | Paginação de Conversations e Messages | ROADMAP, STATE | Depois do S4 |
| 7 | Configuração da automação outbound por Channel/Agent pela interface | ROADMAP, STATE | Depois do S4 |

A candidata 2 é grande; o brainstorm deve fatiá-la em specs menores. A
baseline verde deixou de ser candidata: virou a spec 0002.

## Concluídas

| Nº | Spec | Branch | Concluída em |
|---|---|---|---|
| 0001 | [Conhecimento, RAG e roteamento por inferência (análise)](specs/0001-conhecimento-rag-roteamento/SPEC.md) | — (análise, sem código; fatiada em 0002–0009) | 2026-10-09 |

## Canceladas

| Nº | Spec | Motivo | Data |
|---|---|---|---|
| | | | |

## Divergências de documentação a resolver

Encontradas ao montar este quadro; corrigir na spec que tocar o assunto.

- `ROADMAP.md` chama o próximo corte da agenda de "S4.1"; `STATE.md` e
  `features/SCHEDULING.md` chamam de "S4.2" e registram o S4.1 como aplicado.
- `ROADMAP.md` não lista K5 nem K6. `STATE.md` já registra os embeddings
  estruturados (K5) como prontos, enquanto
  `features/KNOWLEDGE_ONBOARDING_AND_RAG.md` ainda descreve K5 como fase futura.
