# GuildBox — Roadmap

Prioridade:

`estabilidade → fluxo completo → experiência → produção → monetização → expansão`

## Concluído

### Fundação do MVP

- [x] autenticação, Company, equipe e permissões;
- [x] canais e Funcionários Virtuais;
- [x] conhecimento estruturado e documentos;
- [x] pgvector, embeddings e retrieval;
- [x] Playground, Conversations, handoff e outbox;
- [x] Instagram inbound/outbound;
- [x] frontend de operação manual;
- [x] Connect flow e saúde Zernio;
- [x] agenda administrativa S0–S3;
- [x] agenda conversacional S4 inicial;
- [x] troca controlada de Channel do Agent.

## Agora

### S4.1 — Refinos e validação real da agenda

1. teste E2E Instagram/Zernio;
2. preferência de profissional por nome;
3. períodos naturais como “fim da tarde”;
4. preview no Playground sem efeitos reais;
5. reoferta quando o horário ficar indisponível;
6. sinais visuais de draft na conversa, se necessário.

Critério: o fluxo real pelo Instagram permite solicitar, escolher e confirmar
um horário; o Agent não inventa IDs, preços ou disponibilidade e a reserva
aparece na agenda.

## Depois do S4

### Fechar MVP operacional Instagram

- configuração de automação por Channel/Agent;
- paginação de conversas e mensagens;
- drainer periódico e alerta de dead-letter;
- fluxo completo executado sem terminal.

### Preparar produção

- Resend;
- S3/R2;
- Neon e Upstash;
- backups, logs, métricas e alertas;
- retenção, segurança, acessibilidade e E2E.

### Monetização

- Stripe;
- assinatura;
- planos Basic/Pro;
- ledger de créditos;
- margem sobre IA;
- suspensão comercial sem apagar dados.

Não aplicar bloqueios comerciais antes da validação do fluxo principal.

## Consolidação

- WhatsApp;
- anexos;
- notificações;
- relatórios básicos;
- melhorias de memória e busca;
- remarcação e cancelamento pelo Agent.

## Expansão

- GiroBox e agendas externas;
- CRM/ERP;
- novos canais;
- múltiplas unidades;
- analytics;
- API pública, webchat e marketplace;
- fluxos de automação.

## Critério para iniciar um item

1. pertence à fase atual;
2. possui regra de domínio;
3. possui contrato verificável;
4. não duplica funcionalidade;
5. tem critério de conclusão e testes.
