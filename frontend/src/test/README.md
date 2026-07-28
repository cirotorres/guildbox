# Frontend tests

Esta pasta concentra a infraestrutura e as specs do frontend.

- `setup.ts`: setup global do Vitest e Testing Library.
- `specs/app`: testes de rotas e composicao principal do app.
- `specs/api`: testes dos clientes HTTP e contratos usados pelo frontend.
- `specs/auth`: testes de sessao e autenticacao local.
- `specs/features`: testes de regras de UI/feature que nao dependem de renderizacao completa.

Ao criar novos testes, espelhe a area do codigo de producao dentro de `specs`. Exemplo:

- `src/api/channels.ts` -> `src/test/specs/api/channels.test.ts`
- `src/features/agents/agentForm.ts` -> `src/test/specs/features/agents/agentForm.test.ts`
