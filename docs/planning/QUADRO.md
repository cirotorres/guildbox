# GuildBox — Quadro de specs

Acompanha o ciclo de cada spec. Processo e regras em [README.md](README.md).
Atualizar sempre que uma spec mudar de status.

**Atualização:** 2026-10-09

## Momento atual

- **Spec ativa:** nenhuma em implementação. A próxima a abrir branch é a
  [0002 — Baseline verde](specs/0002-baseline-verde/SPEC.md).
- **Análise concluída:** [0001 — Conhecimento, RAG e roteamento por
  inferência](specs/0001-conhecimento-rag-roteamento/SPEC.md), aprovada em
  2026-10-09 com a observação da D3 (refinamento por Agent fica no Agent) e
  fatiada nas specs 0002 a 0009, todas com `SPEC.md` aprovada e `PLANO.md`
  escrito; a ordem de execução está abaixo.
- **Specs formais anteriores:** nenhuma. Até aqui o planejamento vivia em
  `ROADMAP.md`, `STATE.md` e nos documentos de funcionalidade.
- **Baseline do backend:** vermelha. `pytest -q` com 348 aprovados e 26
  reprovados; `ruff check .` com 9 avisos; Alembic em `b6a4f8d2c913`. Detalhe
  por grupo em
  [../backend/TECNICO.md](../backend/TECNICO.md#estado-da-suíte-e-do-lint).
- **Trabalho em aberto no código:** agenda conversacional V1 e V2. Os commits
  `3e42d5d` e `8032564` deixaram testes de `scheduling` e do pipeline de
  conversa divergentes do comportamento atual.
- **Bloqueio para TDD:** a regra de baseline verde não é atendida. A primeira
  spec precisa resolver isso.

## Antes da primeira spec

Pendências de repositório, sem spec:

- [ ] levar o conteúdo de `feat/fixes` para `main` (sete commits de produto
      nunca integrados) e encerrar essa branch;
- [ ] registrar em commit a documentação de `docs/backend/` e `docs/planning/`;
- [ ] apagar branches locais de sessão sem uso.

## Em andamento

| Nº | Spec | Status | Branch | Início |
|---|---|---|---|---|
| 0002 | [Baseline verde](specs/0002-baseline-verde/SPEC.md) | aprovada | `fix/0002-baseline-verde` | |
| 0003 | [Perfil da Empresa, políticas e comportamento do Agent](specs/0003-perfil-empresa-destinos/SPEC.md) | aprovada | `feat/0003-perfil-empresa-destinos` | |
| 0004 | [Onboarding dividido](specs/0004-onboarding-dividido/SPEC.md) | aprovada | `feat/0004-onboarding-dividido` | |
| 0005 | [Prompt e contexto](specs/0005-prompt-e-contexto/SPEC.md) | aprovada | `feat/0005-prompt-e-contexto` | |
| 0006 | [Catálogo como consulta](specs/0006-catalogo-consulta/SPEC.md) | aprovada | `feat/0006-catalogo-consulta` | |
| 0007 | [Pipeline do novato](specs/0007-pipeline-novato/SPEC.md) | aprovada | `feat/0007-pipeline-novato` | |
| 0008 | [Roteador por inferência, fase 1](specs/0008-roteador-inferencia-f1/SPEC.md) | aprovada | `feat/0008-roteador-inferencia-f1` | |
| 0009 | [Roteador por inferência, fase 2 e limpeza](specs/0009-roteador-tools-limpeza/SPEC.md) | aprovada, condicionada à meta da 0008 | `feat/0009-roteador-tools-limpeza` | |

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
