# GuildBox — Guia mestre de execução da refatoração 0002–0009

**Status:** preparado para execução, ainda não iniciado
**Estratégia:** 2 ciclos máximos, uma única branch isolada, sem integração em `main` durante a execução
**Fonte de verdade funcional:** `docs/planning/specs/0002-*/SPEC.md` até `0009-*/SPEC.md`
**Fonte de verdade de tarefas:** os `PLANO.md` correspondentes, com as emendas obrigatórias deste guia

---

## 1. Objetivo

Executar a refatoração planejada nas specs 0002–0009 em no máximo dois ciclos
grandes, mantendo todo o trabalho isolado da `main` até uma revisão final.

Este documento não substitui as SPECs. Ele coordena a ordem, os gates,
autocorreções, isolamento Git, verificações e handoffs.

Quando houver conflito entre um `PLANO.md` antigo e uma **Emenda obrigatória**
deste guia, este guia prevalece. Regras funcionais continuam pertencendo à
`SPEC.md` correspondente.

---

## 2. Isolamento Git obrigatório

Baseline documental atual:

- repositório: `/home/ciro/dev/prog/guildbox`
- branch de origem: `feat/fixes`
- commit de referência ao criar este guia: `7dad04d611a1a9ec8d1ea4fc6c79166c0a4f1423`
- `main` NÃO deve receber merge durante os dois ciclos.

Criar a branch única de integração **diretamente em uma worktree dedicada**,
sem trocar a branch do repositório raiz:

```bash
cd /home/ciro/dev/prog/guildbox
git status --short --branch
git worktree add -b feat/refactor-0002-0009 \
  /home/ciro/dev/prog/guildbox-refactor-0002-0009 \
  7dad04d611a1a9ec8d1ea4fc6c79166c0a4f1423
```

Se a branch `feat/refactor-0002-0009` já existir e não estiver ocupada por
outra worktree:

```bash
git worktree add /home/ciro/dev/prog/guildbox-refactor-0002-0009 \
  feat/refactor-0002-0009
```

O repositório raiz permanece em `feat/fixes`. Não recriar a branch nem
rebasear silenciosamente.

### Restrições dos dois ciclos

- **NO MERGE em `main`**
- **NO PUSH**, salvo autorização posterior explícita
- **NO DEPLOY**
- **NO alteração em produção**
- não reescrever histórico já compartilhado
- não apagar a branch `feat/fixes`
- commits pequenos por tarefa/spec são desejados; não fazer um único commit
  gigante ao final.

A branch `feat/refactor-0002-0009` é a linha contínua dos dois ciclos.
O Ciclo 2 começa exatamente no HEAD verde do Ciclo 1.

---

## 3. Por que dois ciclos

O conjunto possui oito specs e aproximadamente 3.500 linhas de documentação
de SPEC/PLANO, além de:

- correção da baseline e isolamento de testes;
- migrations e migração de dados;
- Perfil da Empresa, políticas e comportamento do Agent;
- novo onboarding e mudanças de frontend;
- reindexação assíncrona;
- reestruturação do prompt/RAG;
- catálogo estruturado;
- planner por inferência;
- avaliação quantitativa;
- tools;
- remoção do roteador determinístico e da agenda V1.

Executar tudo em um único ciclo aumentaria demais o raio de investigação em
caso de regressão. Dois ciclos preservam velocidade sem perder um checkpoint
forte entre a fundação e a troca do cérebro de roteamento.

---

## 4. Ordem mestre

### Ciclo 1 — Fundação operacional

Executar, nesta ordem:

1. **0002 — Baseline verde**
2. **0003 — Perfil da Empresa, políticas e comportamento do Agent**
3. **0004 — Onboarding dividido**
4. **0007 — Pipeline do novato e reindexação automática**

Referências:

- `docs/planning/specs/0002-baseline-verde/SPEC.md`
- `docs/planning/specs/0002-baseline-verde/PLANO.md`
- `docs/planning/specs/0003-perfil-empresa-destinos/SPEC.md`
- `docs/planning/specs/0003-perfil-empresa-destinos/PLANO.md`
- `docs/planning/specs/0004-onboarding-dividido/SPEC.md`
- `docs/planning/specs/0004-onboarding-dividido/PLANO.md`
- `docs/planning/specs/0007-pipeline-novato/SPEC.md`
- `docs/planning/specs/0007-pipeline-novato/PLANO.md`

Motivo da composição: 0004/0007 formam o ramo de onboarding/operação e só
dependem de 0003/0004. O QUADRO permite trocar este grupo com 0005/0006,
desde que não sejam executados em paralelo.

### Ciclo 2 — IA, RAG e roteamento

Executar, nesta ordem:

1. **0005 — Prompt e contexto**
2. **0006 — Catálogo como consulta**
3. **0008 — Roteador por inferência, fase 1**
4. **0009 — Tools e limpeza**, **somente se o gate quantitativo da 0008 passar**

Referências:

- `docs/planning/specs/0005-prompt-e-contexto/SPEC.md`
- `docs/planning/specs/0005-prompt-e-contexto/PLANO.md`
- `docs/planning/specs/0006-catalogo-consulta/SPEC.md`
- `docs/planning/specs/0006-catalogo-consulta/PLANO.md`
- `docs/planning/specs/0008-roteador-inferencia-f1/SPEC.md`
- `docs/planning/specs/0008-roteador-inferencia-f1/PLANO.md`
- `docs/planning/specs/0009-roteador-tools-limpeza/SPEC.md`
- `docs/planning/specs/0009-roteador-tools-limpeza/PLANO.md`

A 0009 não é uma etapa obrigatória a qualquer custo. O gate da 0008 é parte
do produto. Falhar a meta significa encerrar o Ciclo 2 com handoff e parecer
de safety stop, não maquiar métricas nem remover o fallback prematuramente.

---

## 5. Emendas obrigatórias aos planos existentes

### E1 — Baseline da 0002 deve ser re-medida no HEAD real

A 0002 contém números históricos de 2026-10-09. Antes de T1:

1. registrar HEAD e `git status`;
2. executar baseline backend completa;
3. registrar quantidade real de testes/falhas;
4. comparar com a tabela histórica;
5. atualizar `Desvios do plano` se os números diferirem.

Não assumir que `348 passed / 26 failed` ainda é a baseline operacional.

### E2 — 0003 não pode reescrever uma migration já aplicada

O PLANO da 0003 descreve T1 criando uma migration aditiva e T9 preenchendo a
mesma revisão com migração de dados/destruição.

**Substituir por duas revisions lineares:**

- migration A: schema estritamente aditivo;
- migration B: migração de dados, conversões, limpeza e drops.

Nunca alterar o conteúdo de uma revision que já foi aplicada durante o ciclo.
O teste de migration deve provar `upgrade anterior → A → B → head`.

### E3 — 0006 assume 0005 concluída

Remover da execução a variante “se 0005 ainda não estiver em main”.
Neste guia, 0005 precede 0006 no mesmo branch. T5 da 0006 deve implementar
diretamente a arquitetura final do bloco de catálogo prevista após 0005.

### E4 — 0007 precisa de recuperação de reindexação órfã

Além do debounce previsto, implementar e testar um caminho de recuperação
para pelo menos estes casos:

- Base ficou `queued` mas o envio ao broker não ocorreu;
- Base ficou `indexing` por worker interrompido/stale;
- falha entre persistência do estado e enqueue.

A solução pode ser um reconciliador/varredura bounded e idempotente ou outro
mecanismo simples coerente com a arquitetura. Não é necessário introduzir
uma infraestrutura grande de outbox, mas **não pode existir estado órfão sem
caminho determinístico de recuperação**.

Registrar no `TECNICO.md` como o recovery é disparado.

### E5 — 0009 deve definir fallback depois de remover o determinístico

Antes de T6 da 0009, congelar por teste o comportamento quando o planner
falhar e o roteador determinístico já não existir.

Cobrir no mínimo:

- timeout;
- provider/HTTP error;
- JSON inválido;
- schema violation.

O fallback final deve ser seguro e explícito, por exemplo esclarecimento
controlado ou oferta de humano conforme o estado. Não deixar referência a
um fallback removido.

### E6 — Tools precisam de limites e precedência terminal

Na 0009, antes de fechar T2/T3:

- limitar quantidade/tamanho do payload devolvido por tool ao modelo;
- limitar rounds conforme a SPEC;
- definir precedência/idempotência quando houver múltiplas `tool_calls`;
- `request_human` e `open_scheduling` são ações terminais e não podem
  executar efeitos duplicados no mesmo turno;
- testes devem cobrir combinação de tool terminal com tool não terminal.

---

## 6. Protocolo de execução por spec

Para cada spec dentro do ciclo:

1. ler `SPEC.md` e `PLANO.md` completos;
2. registrar baseline focada;
3. executar tarefa por tarefa em TDD;
4. Red deve ser observado antes do Green para código novo;
5. executar testes focados da tarefa;
6. executar regressão do módulo afetado;
7. commitar a tarefa quando verde;
8. atualizar `Desvios do plano` imediatamente se a realidade diferir;
9. ao terminar a spec, rodar seus gates completos antes de iniciar a próxima.

Não abrir branches por spec dentro desta operação. A separação é feita pelos
commits e pelo histórico da única branch de refatoração.

---

## 7. Autocorreção autorizada

O executor está autorizado a corrigir autonomamente defeitos descobertos
durante a execução sem pedir aprovação a cada falha, desde que a correção
permaneça dentro da intenção das SPECs.

### Pode autocorrigir

- regressão causada pela tarefa atual;
- imports, lint, tipagem e fixtures;
- teste antigo incompatível com comportamento explicitamente substituído
  pela SPEC;
- isolamento de rede/testes;
- inconsistência de migration ou `alembic check`;
- tenant isolation quebrado por mudança do ciclo;
- serialização/validação de API diretamente afetada;
- race/retry/idempotência diretamente introduzidos pela mudança;
- documentação técnica que ficou incorreta por causa da implementação;
- falhas de build/frontend diretamente relacionadas;
- recovery da fila previsto na E4;
- fallback/guardrails previstos em E5/E6.

### Regras da autocorreção

1. reproduzir a falha;
2. identificar causa, não apenas o sintoma;
3. adicionar/ajustar teste que falhe antes da correção quando aplicável;
4. implementar a menor correção consistente;
5. rodar teste focado;
6. rodar regressão da área;
7. registrar em `Desvios do plano`;
8. incluir no handoff.

Não usar `skip`, `xfail`, redução artificial de assertions ou remoção de
teste para “ficar verde”, exceto testes de funcionalidades explicitamente
removidas pela 0009, que devem ser substituídos pelos cenários equivalentes
do fluxo novo quando ainda houver valor de negócio.

### Limites da autocorreção

Interromper a progressão da spec e emitir safety stop se surgir:

- necessidade de mudar uma decisão de produto não coberta pelas SPECs;
- perda de dados não prevista;
- quebra de isolamento multi-tenant sem solução inequívoca;
- necessidade de credencial/serviço externo não disponível;
- alteração destrutiva de produção;
- contradição entre critérios de aceite que não possa ser resolvida por
  precedência clara;
- gate quantitativo da 0008 não atingido após correções razoáveis.

“Safety stop” não significa abandonar a branch: preservar estado, testes,
commits válidos e gerar handoff completo.

---

## 8. Loop de autocorreção de cada ciclo

Após concluir todas as specs previstas no ciclo:

```text
focused tests
    ↓
full backend suite
    ↓
alembic check / migration tests
    ↓
frontend lint + tests + build
    ↓
classificar falhas
    ├─ regressão do ciclo → corrigir
    ├─ teste obsoleto pela SPEC → reescrever com evidência
    ├─ infra/test isolation → isolar/fail-fast
    └─ decisão fora do escopo → safety stop
    ↓
repetir gates completos
```

Permitir até três passagens completas de correção sistêmica por ciclo.
Correções focadas dentro de uma passagem não contam como novo ciclo.

Se após três passagens o mesmo conjunto estrutural de falhas persistir,
gerar handoff de safety stop em vez de continuar modificando a arquitetura
sem limite.

---

## 9. Gates do Ciclo 1

O Ciclo 1 só termina GREEN quando:

### Backend

```bash
cd backend
./.venv/bin/ruff check .
./.venv/bin/pytest -q
./.venv/bin/alembic check
```

Além disso:

- testes de migration 0003 e 0004 verdes;
- isolamento de rede da 0002 verde;
- nenhuma migration aplicada durante o ciclo foi posteriormente reescrita;
- recovery de reindexação da E4 coberto por teste;
- tenant isolation das novas entidades verde.

### Frontend

```bash
cd frontend
npm run lint
npm test -- --run
npm run build
```

### Documentação

Atualizar os documentos exigidos por 0002/0003/0004/0007 e gerar:

`docs/planning/handoffs/CYCLE1_FOUNDATION_HANDOFF.md`

Usar o template `docs/planning/templates/HANDOFF.md`.

Parecer esperado:

`CYCLE1_GREEN_READY_FOR_CYCLE2`

ou:

`CYCLE1_SAFETY_STOP_<MOTIVO>`

Nenhum merge em `main` ocorre nesse ponto.

---

## 10. Gates do Ciclo 2

O Ciclo 2 começa somente do HEAD GREEN do Ciclo 1.

### 0005 e 0006

Executar integralmente os critérios das duas specs e manter suite completa
verde antes de iniciar 0008.

### Gate 0008

Além da suíte verde, executar a avaliação real prevista pela SPEC:

`make local-eval-router`

Meta para liberar 0009, em **três execuções consecutivas**:

- acurácia ≥ 95% nas 50 frases convertidas;
- acurácia ≥ 90% nos casos com estado;
- p95 ≤ 2,5 s;
- fallback ≤ 3%.

Registrar as três execuções no handoff e em `STATE.md`.

A avaliação real pode usar apenas o provider de desenvolvimento configurado.
Não usar dados/credenciais de produção. Se o provider não estiver disponível,
a 0009 permanece bloqueada.

### 0009

Somente após o gate da 0008:

- implementar tools;
- provar fallback de tools;
- aplicar E5 e E6;
- trocar default conforme a SPEC;
- remover determinístico e V1 em commits separados;
- rodar a suíte após cada bloco de remoção;
- validar migration de limpeza;
- rodar eval final em `llm` e `tools`.

### Verificação final do Ciclo 2

Backend:

```bash
cd backend
./.venv/bin/ruff check .
./.venv/bin/pytest -q
./.venv/bin/alembic check
```

Frontend:

```bash
cd frontend
npm run lint
npm test -- --run
npm run build
```

Avaliação:

```bash
make local-eval-router
make local-eval-router --mode tools
```

Gerar:

`docs/planning/handoffs/CYCLE2_AI_ROUTER_HANDOFF.md`

Parecer final esperado:

`CYCLE2_GREEN_READY_FOR_INDEPENDENT_FINAL_REVIEW_NO_MERGE`

Se a 0008 não liberar a 0009:

`CYCLE2_PARTIAL_GREEN_0005_0006_0008_COMPLETE_0009_BLOCKED_BY_EVAL_GATE`

---

## 11. Handoff obrigatório

Ao final de **cada ciclo**, o executor cria um documento de handoff e o
commita na própria branch.

O handoff deve conter obrigatoriamente:

- branch, worktree, base commit e HEAD final;
- specs executadas e specs não executadas;
- tabela de commits por tarefa;
- migrations criadas, ordem e objetivo;
- arquivos/módulos principais alterados;
- resultados exatos de lint/test/build/alembic;
- avaliações do roteador quando aplicável;
- autocorreções realizadas;
- desvios entre PLANO e implementação;
- decisões tomadas pelo executor;
- riscos conhecidos e dívida remanescente;
- impacto em dados/schema;
- instruções de rollback/reversão local;
- estado do working tree;
- comprovação de **NO MERGE / NO PUSH / NO DEPLOY / NO PROD**;
- ponto exato de retomada;
- parecer formal.

Não escrever “tudo ok” sem evidência numérica.

---

## 12. Critérios de integridade durante os dois ciclos

- Toda alteração de schema exige migration.
- Migration já aplicada nunca é reescrita.
- Nenhum teste acessa rede real por acidente.
- Testes de provider real são explicitamente separados dos testes normais.
- Multi-tenant continua filtrado por `company_id`.
- A remoção de código na 0009 só acontece depois do caminho substituto estar
  verde.
- Nenhuma métrica da 0008 é reduzida para aprovar a 0009.
- Nenhum comportamento antigo é mantido apenas por medo se a SPEC ordena sua
  remoção.
- Nenhum comportamento novo é inventado quando a SPEC não o autoriza.
- Mudanças fora do plano são primeiro registradas como desvio e só então
  implementadas se forem correção necessária ao objetivo.

---

## 13. Encerramento da operação

Mesmo com os dois ciclos GREEN, **não integrar automaticamente em `main`**.

O estado final desejado é:

```text
main
  └─ permanece intacta

feat/fixes
  └─ permanece preservada

feat/refactor-0002-0009
  ├─ Ciclo 1 GREEN
  ├─ handoff Ciclo 1
  ├─ Ciclo 2 GREEN
  └─ handoff Ciclo 2
```

A integração em `main` deve ser uma terceira decisão administrativa de
revisão, não um terceiro ciclo de implementação.

Antes dessa integração futura, executar uma revisão independente do diff
completo `main...feat/refactor-0002-0009`, das migrations e dos dois
handoffs.

---

## 14. Comando de entrada para o executor

O executor deve começar declarando e comprovando:

1. está na worktree/branch dedicada;
2. HEAD de origem é conhecido;
3. `main` não será alterada;
4. leu este guia;
5. leu SPEC+PLANO da 0002;
6. iniciará pela re-medição da baseline, não pela implementação;
7. autocorreção está autorizada somente nos limites da seção 7;
8. ao fim do ciclo produzirá handoff usando o template oficial.

Depois disso, executar o Ciclo 1 até GREEN ou safety stop, sem solicitar
aprovação intermediária para correções normais de implementação.
