# GuildBox — Planejamento

Pasta única para specs e planos de execução. Toda implementação nasce aqui,
passa por TDD em uma branch própria e só termina com a verificação registrada.

Papéis dos documentos, para não haver planejamento paralelo:

| Documento | Responde |
|---|---|
| [../ROADMAP.md](../ROADMAP.md) | em que ordem os marcos acontecem |
| [QUADRO.md](QUADRO.md) | qual spec está ativa, o que está na fila e o que foi concluído |
| `specs/NNNN-slug/SPEC.md` | o que será construído e como saber que ficou pronto |
| `specs/NNNN-slug/PLANO.md` | em que passos será construído e a evidência de cada verificação |
| [../STATE.md](../STATE.md) | o que existe hoje |
| [../HISTORY.md](../HISTORY.md) | o que já foi feito |

O ROADMAP continua dono da sequência. O QUADRO só acompanha specs; ele não
reordena marcos.

## Estrutura

```text
docs/planning/
├── README.md        este processo
├── QUADRO.md        spec ativa, fila e concluídas
├── templates/
│   ├── SPEC.md
│   └── PLANO.md
└── specs/
    └── NNNN-slug/
        ├── SPEC.md
        └── PLANO.md
```

`NNNN` é sequencial com quatro dígitos e nunca é reutilizado. `slug` é curto,
em minúsculas e com hífens, por exemplo `0001-baseline-agenda`.

## Regras fixas

1. **Uma spec em implementação por vez.** A próxima só começa quando a atual
   está concluída ou cancelada no QUADRO.
2. **Uma branch por spec.** Nome `feat/NNNN-slug` (ou `fix/`, `docs/`,
   `chore/` com o mesmo número), criada a partir de `main` atualizada. Além de
   `main`, só existe a branch da spec ativa. Não há branch acumuladora.
3. **TDD em toda tarefa de código.** O teste é escrito e visto falhar antes da
   implementação. A falha esperada fica registrada no PLANO.
4. **Baseline verde antes de começar.** `ruff`, `pytest` e `alembic check`
   passam em `main` antes de abrir a branch. Uma baseline vermelha é tratada
   como a primeira spec, não como ruído.
5. **Nada de código sem spec aprovada e plano escrito.** Correções triviais
   (typo, texto de doc) ficam fora desta regra e vão em `docs/` ou `chore/`.
6. **Só termina com evidência.** Cada critério de aceite aponta para um teste
   ou um passo manual executado, com comando, resultado e data.

## Etapas

| # | Etapa | Entrada | Saída | Status no QUADRO |
|---|---|---|---|---|
| 0 | Candidata | item do ROADMAP ou dívida do [TECNICO.md](../backend/TECNICO.md) | linha na fila | candidata |
| 1 | Brainstorm | candidata escolhida | `SPEC.md` em rascunho | rascunho |
| 2 | Aprovação da spec | rascunho revisado | `SPEC.md` aprovada, com critérios de aceite numerados | aprovada |
| 3 | Plano de execução | spec aprovada | `PLANO.md` com tarefas em TDD | aprovada |
| 4 | Implementação | plano + baseline verde | commits por tarefa na branch da spec | em implementação |
| 5 | Verificação | todas as tarefas concluídas | tabela de verificação e critérios preenchidos no PLANO | em verificação |
| 6 | Encerramento | verificação aprovada | docs atualizados, merge em `main`, branch apagada | concluída |

### 1. Brainstorm

Usar a skill `brainstorming` do plugin `superpowers`. Ela conduz a conversa
(perguntas, alternativas, desenho) antes de qualquer código. Ao iniciar,
informar que:

- o resultado vai para `docs/planning/specs/NNNN-slug/SPEC.md`, no formato de
  [templates/SPEC.md](templates/SPEC.md), mesmo que a skill sugira outro
  caminho padrão;
- o contexto técnico está em [../backend/MAPA.md](../backend/MAPA.md) e
  [../backend/TECNICO.md](../backend/TECNICO.md).

Quando o brainstorm cobre vários marcos de uma vez, o resultado pode ser uma
**spec de análise**: ela mapeia o estado atual, registra decisões e propõe o
fatiamento, sem critérios de aceite próprios. Uma spec de análise é
"aprovada" quando as decisões são aceitas e "concluída" no momento em que
vira specs filhas aprovadas, sem passar por branch ou implementação
(exemplo: `0001`).

### 2. Aprovação da spec

A spec é aprovada por quem pediu a feature. Aprovar significa: escopo e fora de
escopo fechados, critérios de aceite verificáveis e decisões em aberto
resolvidas ou explicitamente adiadas. Mudança de escopo depois disso volta a
spec para rascunho.

### 3. Plano de execução

Usar a skill `writing-plans` do mesmo plugin, com saída em
`docs/planning/specs/NNNN-slug/PLANO.md` no formato de
[templates/PLANO.md](templates/PLANO.md). Cada tarefa é pequena, cita os
arquivos, o teste que falha primeiro e os critérios de aceite que cobre. Todo
critério de aceite precisa estar coberto por ao menos uma tarefa.

### 4. Implementação

```bash
git switch main && git pull
git switch -c feat/NNNN-slug
```

Registrar a baseline no PLANO e seguir tarefa a tarefa: red, green, refactor,
commit. As skills `test-driven-development` e `executing-plans` apoiam esta
etapa. Se algo fora do plano aparecer, o plano é atualizado antes do código.

### 5. Verificação

Backend:

```bash
cd backend
./.venv/bin/ruff check .
./.venv/bin/pytest -q
./.venv/bin/alembic check
```

Frontend, quando a spec o toca:

```bash
cd frontend
npm run lint
npm test -- --run
npm run build
```

Os resultados entram na tabela de verificação do PLANO, junto com a evidência
de cada critério de aceite. A skill `verification-before-completion` apoia
esta etapa.

### 6. Encerramento

- atualizar os documentos afetados, conforme a regra de manutenção do
  [README da raiz](../../README.md): `STATE.md`, documento da funcionalidade,
  `API.md`, `backend/MAPA.md`, `ROADMAP.md` e uma entrada em `HISTORY.md`;
- merge da branch em `main` e exclusão da branch local e remota;
- mover a spec para "Concluídas" no [QUADRO.md](QUADRO.md) com a data.

## Definição de pronto

- [ ] todos os critérios de aceite com evidência no PLANO;
- [ ] `ruff`, `pytest` e `alembic check` verdes na branch;
- [ ] nenhum teste desativado ou afrouxado sem registro na spec;
- [ ] documentos afetados atualizados;
- [ ] branch integrada em `main` e apagada;
- [ ] QUADRO atualizado.
