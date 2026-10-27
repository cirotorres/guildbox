# GuildBox — Produto e regras de negócio

Fonte canônica da proposta, do escopo e das regras duradouras do produto.

## Proposta

O GuildBox permite que pequenas empresas criem e operem Funcionários Virtuais
que atendem clientes com o conhecimento e as regras da empresa. O usuário
gerencia funcionários, canais, conhecimento e conversas; detalhes como prompts,
embeddings, tokens, filas e IDs externos permanecem invisíveis.

O produto não é um construtor genérico de chatbots. Seu foco é atendimento
operacional confiável, com controle humano e isolamento por empresa.

## Validação atual

O primeiro MVP deve permitir, sem SQL ou terminal:

1. criar uma Company e seu Owner;
2. convidar Operators;
3. cadastrar e conectar um Instagram;
4. criar um Funcionário Virtual;
5. cadastrar e associar conhecimento;
6. validar respostas no Playground;
7. ativar o Agent;
8. receber e responder uma DM;
9. transferir e devolver uma conversa ao atendimento humano;
10. administrar manualmente profissionais e agendamentos.

Não fazem parte da validação atual:

- bloqueios ou diferenças por plano;
- Stripe, assinatura e cobrança de créditos;
- WhatsApp, Messenger e múltiplos canais da mesma plataforma por unidade;
- relatórios avançados, marketplace e automações genéricas;
- integrações externas de agenda.

## Conceitos principais

### Company

É o tenant. Usuários, canais, Agents, conhecimento, clientes, conversas,
mensagens, profissionais e reservas pertencem a uma Company. A Company é sempre
derivada da autenticação ou de uma relação já validada pelo servidor.

### User

- `Owner`: administra empresa, equipe, configuração publicada, canais e
  integrações;
- `Operator`: opera atendimento e reservas e propõe mudanças quando a
  configuração for protegida.

Permissão é segurança, não limitação comercial.

### Channel

Representa um canal lógico da Company. Cadastro, conexão externa e ativação são
estados diferentes. No MVP, somente Instagram é funcional.

### Agent

É o Funcionário Virtual. Possui identidade, objetivo, personalidade, regras,
comportamento (tom, emojis, identificação, quando chamar humano, assuntos
proibidos, o que nunca prometer), fuso, agenda de atendimento, comportamento
fora do horário, Channel e Bases associadas. Somente um Agent pode estar ativo
por Channel.

### Perfil da Empresa

Fatos institucionais da Company (nome, segmento, descrição, ofertas,
diferenciais, o que não atende, endereço, horário, feriados, pagamento, acesso
e contatos). É único por Company, não pertence a nenhuma Base e todo Agent da
Company o recebe.

### Knowledge Base

Agrupa políticas visíveis ao cliente, FAQ, produtos, serviços e documentos. Um
Agent consulta apenas Bases ativas explicitamente associadas a ele. Cada
Company tem no máximo uma Base principal, onde o Perfil é indexado.

### Conversation

Preserva Customer, Channel, Agent, mensagens e estado operacional:

- `open`: IA pode atuar;
- `waiting_human`: aguarda atendente;
- `human_active`: atendente assumiu;
- `closed`: encerrada.

IA e humano não respondem simultaneamente.

## Regras obrigatórias

### Multiempresa e segurança

1. Toda consulta e mutação de negócio é isolada por Company.
2. IDs de outro tenant são tratados como inexistentes.
3. Segredos, tokens e IDs externos não são expostos ao frontend.
4. Credenciais ficam somente em variáveis de ambiente do servidor.
5. Operações externas usam idempotência, auditoria e estado persistido.

### Canais e entrega

6. Um Channel conectado não pode ser removido sem desconexão.
7. A Zernio é infraestrutura; o GuildBox continua dono de Companies,
   Conversations, Messages, Agents e regras.
8. Respostas são persistidas antes da tentativa de entrega.
9. Handoff ou atendimento humano suspende a IA até uma ação explícita.
10. O modo de entrega e sua trava global são configurações do backend.

### Funcionários Virtuais e conhecimento

11. Agent nasce pausado e só atua quando publicado e operacional.
12. Operator não altera silenciosamente configuração publicada; usa proposta.
13. Conhecimento arquivado não participa da resposta.
14. Ausência de evidência suficiente gera resposta conservadora e handoff.
    "Ausência de evidência" significa sem fontes recuperadas e sem Perfil: o
    Perfil da Empresa publicado conta como evidência institucional para
    perguntas sobre a empresa.
15. Personalidade modifica o tom, nunca remove proteções da plataforma.
16. Playground não persiste conversa nem envia mensagem externa.

### Documentos e IA

17. Upload, processamento e indexação são fases técnicas separadas.
18. Somente conteúdo indexado e pertencente às Bases do Agent entra no RAG.
19. Embeddings auxiliam recuperação; não são fonte de autorização.
20. O LLM não fornece `company_id`, preço, duração ou IDs confiáveis.
21. Uso de modelo é observado tecnicamente sem expor segredos ao cliente.

### Agendamentos

22. Serviços agendáveis reutilizam o catálogo estruturado.
23. Disponibilidade de profissionais é dado relacional, não vetorial.
24. Horário de atendimento do Agent e agenda do profissional são independentes.
25. O backend valida serviço, profissional, duração e sobreposição.
26. Criação é idempotente e o PostgreSQL impede reservas confirmadas
    sobrepostas para o mesmo profissional.
27. Nome, preço, duração e profissional são preservados como snapshots.
28. Reserva feita pelo Agent exige confirmação explícita e mensagem de origem.
29. O LLM conduz a coleta, mas nunca grava ou cancela uma reserva diretamente.

### Planos e monetização

30. Durante a validação, `PLAN_LIMITS_ENABLED=false` impede bloqueios
    comerciais.
31. Owner/Operator continuam respeitando permissões mesmo sem planos.
32. Stripe e margem sobre créditos de IA permanecem planejados, não ativos.

### Perfil e destinos do conhecimento

33. Refinamento por Agent é no Agent: um fato que só um Agent conhece
    (`profile_extra_context`) ou um campo do Perfil que ele não deve usar
    (`profile_excluded_fields`) nunca altera o Perfil da Empresa.
34. Cada informação tem um destino: fato da empresa vai para o Perfil, texto
    dizível sobre condições vai para Políticas, jeito de atender vai para o
    comportamento do Agent. O onboarding publica pelo destino declarado em cada
    pergunta.
35. O checklist de prontidão orienta, mas não bloqueia: ativar um Funcionário
    com a operação incompleta pede confirmação, nunca é impedido.

## Critério de evolução

Uma nova entidade ou regra só deve ser criada quando representar um conceito de
negócio real. Detalhes técnicos permanecem internos aos módulos. Mudanças nas
regras acima exigem atualização deste documento e testes correspondentes.
