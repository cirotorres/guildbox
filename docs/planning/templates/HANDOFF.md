# GuildBox — Handoff de ciclo

> Copiar este template para `docs/planning/handoffs/<ARQUIVO>.md` e preencher
> com evidência real. Não apagar seções; usar “não aplicável” quando necessário.

## Identificação

| Campo | Valor |
|---|---|
| Ciclo | |
| Data | |
| Branch | |
| Worktree | |
| Base commit | |
| HEAD final | |
| Executor | |

## Escopo executado

- Specs concluídas:
- Specs parciais:
- Specs não iniciadas:
- Emendas do guia aplicadas:

## Resultado por spec

| Spec | Status | Principais mudanças | Evidência |
|---|---|---|---|
| | | | |

## Commits

| Commit | Tarefa/spec | Descrição |
|---|---|---|
| | | |

## Migrations

| Revision | Depende de | Tipo | Objetivo | Teste |
|---|---|---|---|---|
| | | | | |

Confirmar explicitamente:

- [ ] nenhuma revision aplicada foi reescrita depois;
- [ ] upgrade até head funciona;
- [ ] `alembic check` está limpo.

## Autocorreções

| Problema encontrado | Causa raiz | Correção | Teste/evidência |
|---|---|---|---|
| | | | |

## Desvios dos PLANOs

| Spec/tarefa | Plano original | Implementado | Motivo |
|---|---|---|---|
| | | | |

## Verificação

### Backend

| Comando | Resultado |
|---|---|
| `ruff check .` | |
| `pytest -q` | |
| `alembic check` | |

### Frontend

| Comando | Resultado |
|---|---|
| `npm run lint` | |
| `npm test -- --run` | |
| `npm run build` | |

### Avaliações adicionais

| Comando/cenário | Resultado |
|---|---|
| | |

## Riscos e pendências

-

## Impacto em dados e schema

-

## Rollback/reversão local

-

## Estado Git final

Registrar:

```bash
git status --short --branch
git log --oneline --decorate -20
```

Confirmar:

- [ ] NO MERGE em `main`
- [ ] NO PUSH, salvo autorização explícita registrada
- [ ] NO DEPLOY
- [ ] NO alteração em produção
- [ ] working tree limpo ou arquivos pendentes explicitamente listados

## Próximo ponto de retomada

- Próxima spec/tarefa:
- Pré-condições:
- Comando/teste inicial:

## Parecer formal

`PREENCHER_COM_O_PARECER_DO_CICLO`
