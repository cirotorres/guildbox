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

### K1 — Knowledge Onboarding e RAG natural

1. documentar a arquitetura de onboarding de conhecimento; **concluído**
2. definir quais respostas viram Perfil, FAQ, Políticas, Produtos, Serviços e
   fontes semânticas; **concluído no schema K2; destinos executáveis no
   template v2 (spec 0003)**
3. planejar a evolução do AI Engine para usar fontes estruturadas como contexto
   do modelo, reduzindo respostas secas de FAQ; **concluído na spec 0005
   (K6): system com Ficha da Empresa, histórico como turnos, modelo sempre
   escreve a resposta**
4. manter agendamento fora deste corte, como skill/transação separada.

Critério: existir um contrato claro para uma empresa alimentar o Agent por
onboarding guiado, sem exigir PDFs ou conhecimento técnico sobre RAG.

### K3 — Publicação do onboarding em conhecimento estruturado

1. criar tabelas ou modelos para runs/templates/publications; **concluído**
2. gerar preview a partir das respostas; **concluído**
3. publicar em Knowledge Base existente; **concluído**
4. criar/atualizar FAQ, Políticas, Produtos e Serviços com origem rastreável;
   **concluído no backend inicial**
5. preservar edição manual e evitar duplicidade em republicações. **concluído
   na spec 0003: produtos/serviços atualizam por nome, FAQ/políticas por
   `source_code` e o Perfil por merge (campo omitido não apaga)**

Critério: um onboarding respondido em rascunho consegue gerar conhecimento
estruturado editável sem indexação semântica ainda.

### K4 — Tela interna de onboarding de conhecimento

0. manter perguntas/categorias em arquivo editável e expor template por API;
   **concluído em K4.0**
1. criar tela guiada dentro de Conhecimento; **concluído em K4.1 inicial;
   onboarding da Empresa em passos e do Funcionário em etapas na spec 0004**
2. salvar rascunho em `onboarding-runs`; **concluído**
3. exibir preview antes de publicar; **concluído**
4. publicar conteúdo gerado na Base; **concluído**
5. transformar listas JSON em campos repetíveis; **concluído em K4.2**
6. criar nova revisão após uma publicação; **concluído em K4.3**
7. destacar campos obrigatórios não preenchidos; **concluído em K4.4**
8. permitir editar/remover itens gerados depois da publicação; **concluído na
   spec 0003: políticas, FAQ e catálogo nas abas da Base, Perfil em
   Configurações, comportamento no formulário do Agent**
9. mostrar completude e lacunas da base com validação visual; **concluído na
   spec 0004: Revisão do onboarding com completude, faixa textual e lacunas**
10. preparar preview para edição item a item antes de publicar; **pendente**

Critério: uma empresa consegue alimentar o Funcionário Virtual pelo GuildBox sem
precisar subir PDF ou preencher formulário externo.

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
