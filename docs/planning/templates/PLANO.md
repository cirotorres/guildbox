# NNNN — Plano de execução

| Campo | Valor |
|---|---|
| Spec | [SPEC.md](SPEC.md) |
| Branch | `feat/NNNN-slug` |
| Iniciado em | AAAA-MM-DD |
| Concluído em | |

## Baseline

Executada em `main` antes de abrir a branch. Precisa estar verde.

| Verificação | Comando | Resultado | Data |
|---|---|---|---|
| Lint | `ruff check .` | | |
| Testes | `pytest -q` | | |
| Schema | `alembic check` | | |

## Tarefas

Uma tarefa por comportamento. Ordem de execução de cima para baixo.

### T1 — título

- Critérios cobertos: CA-1
- Arquivos: `backend/app/...`, `backend/tests/...`
- [ ] **Red**: teste `tests/test_x.py::test_y` escrito. Comando:
      `pytest -q tests/test_x.py::test_y`. Falha esperada: ...
- [ ] **Green**: implementação mínima; o mesmo comando passa.
- [ ] **Refactor**: limpeza sem mudar comportamento; suíte do módulo verde.
- [ ] **Commit**: `feat(modulo): ...`

### T2 — título

- Critérios cobertos:
- Arquivos:
- [ ] **Red**:
- [ ] **Green**:
- [ ] **Refactor**:
- [ ] **Commit**:

## Desvios do plano

Tudo que mudou em relação ao plano original, com o motivo. Vazio se nada mudou.

## Verificação final

Executada na branch, depois da última tarefa.

| Verificação | Comando | Resultado | Data |
|---|---|---|---|
| Lint | `ruff check .` | | |
| Testes | `pytest -q` | | |
| Schema | `alembic check` | | |
| Frontend (se aplicável) | `npm run lint && npm test -- --run && npm run build` | | |

| Critério | Evidência (teste ou passo manual) | Resultado |
|---|---|---|
| CA-1 | | |
| CA-2 | | |

## Encerramento

- [ ] `docs/STATE.md`
- [ ] documento da funcionalidade
- [ ] `docs/API.md`, se o contrato HTTP mudou
- [ ] `docs/backend/MAPA.md`, se a estrutura mudou
- [ ] `docs/ROADMAP.md`, se um marco foi concluído
- [ ] entrada em `docs/HISTORY.md`
- [ ] merge em `main` e branch apagada
- [ ] `docs/planning/QUADRO.md` atualizado
