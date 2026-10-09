# GuildBox — Quadro de specs

Acompanha o ciclo de cada spec. Processo e regras em [README.md](README.md).
Atualizar sempre que uma spec mudar de status.

**Atualização:** 2026-10-08

## Momento atual

- **Spec ativa:** nenhuma.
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
| | | | | |

## Fila de candidatas

Ainda sem número e sem pasta: o número é atribuído quando o brainstorm começa.
A ordem segue a fase do ROADMAP; a primeira linha é pré-requisito das demais.

| Ordem | Candidata | Origem | Fase do ROADMAP |
|---|---|---|---|
| 1 | Baseline verde da agenda: decidir, teste a teste, se vale o teste ou o código nos 26 casos reprovados, e zerar os avisos do Ruff | [TECNICO.md](../backend/TECNICO.md#estado-da-suíte-e-do-lint) | pré-requisito |
| 2 | Agenda S4.2: reoferta quando o horário fica indisponível, preview no Playground sem persistir, profissional por nome, períodos naturais, testes de conversa simulada da V2 e validação E2E Instagram/Zernio | [SCHEDULING.md](../features/SCHEDULING.md), [SCHEDULING_AGENT_V2.md](../features/SCHEDULING_AGENT_V2.md) | Agora |
| 3 | Onboarding K4.5: editar item a item no preview, editar ou remover itens já publicados, completude e lacunas da base | [ROADMAP.md](../ROADMAP.md) K4 itens 8 a 10 | Agora |
| 4 | AI Engine mais natural (K6): fontes estruturadas como contexto do modelo, menos resposta direta de FAQ | [KNOWLEDGE_ONBOARDING_AND_RAG.md](../features/KNOWLEDGE_ONBOARDING_AND_RAG.md) | Agora |
| 5 | Drainer periódico do outbox e alerta de dead-letter | [TECNICO.md](../backend/TECNICO.md#dívidas-e-inconsistências-observadas), ROADMAP | Depois do S4 |
| 6 | Paginação de Conversations e Messages | ROADMAP, STATE | Depois do S4 |
| 7 | Configuração da automação outbound por Channel/Agent pela interface | ROADMAP, STATE | Depois do S4 |

A candidata 2 é grande; o brainstorm deve fatiá-la em specs menores.

## Concluídas

| Nº | Spec | Branch | Concluída em |
|---|---|---|---|
| | | | |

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
