# GuildBox — Fluxo de conversa, intenções e busca de conhecimento

Este documento explica como uma mensagem recebida vira resposta do Funcionário
Virtual. Ele existe para facilitar diagnóstico e manutenção quando o Agent
classifica uma intenção errada, não encontra conhecimento ou chama humano antes
da hora.

## Mapa rápido

```text
mensagem recebida
→ Agent Runtime
→ classificação de intenção
→ capabilities determinísticas, como agenda
→ AI Engine, se nenhuma capability resolver
→ resposta instantânea, se aplicável
→ busca estruturada lexical
→ busca vetorial em documentos, se a estruturada não encontrou evidência
→ montagem do prompt
→ modelo principal
→ validação segura
→ persistência da mensagem
→ outbox/entrega pelo canal
```

O classificador de intenção não é um Agent cadastrado no banco. Ele é uma
camada interna em `backend/app/agent_runtime/` e não responde ao cliente. Sua
função é somente decidir a rota provável da mensagem.

## Camadas de intenção

A função usada pelo runtime é `classify_intent()` em
`backend/app/agent_runtime/intent_classifier.py`. Internamente ela chama
`classify_intent_decision()`, que monta candidatos com score e escolhe a
intenção vencedora por margem.

A ordem atual é:

1. **Determinístico inicial**

   Usa regras simples em `backend/app/agent_runtime/intents.py`.

   Exemplos:

   - “olá tudo bem?” → `greeting`;
   - “obrigado” → `thanks`;
   - “tá certo” → `acknowledgement`;
   - “não entendi” → `clarification_request`;
   - “quero falar com atendente” → `human_request`;
   - “você é uma agente virtual?” → `agent_identity_question`;
   - “quero marcar um horário” → `appointment_create_request`;
   - “vocês trabalham com agendamento?” → `appointment_info_question`.

   Cumprimento, agradecimento, despedida, pergunta sobre identidade virtual,
   pedido humano, confirmações curtas e pedidos de explicação são intenções
   bloqueantes: quando detectadas, não chamam embeddings nem LLM pequeno.

   As demais intenções determinísticas entram como candidatas no rerank final.
   Hoje elas recebem score interno alto quando são fortes e score menor quando
   são ambíguas, como `appointment_ambiguous`.

2. **Intent embeddings opcional**

   Ativado por:

   ```env
   INTENT_EMBEDDINGS_ENABLED=true
   ```

   A mensagem do cliente é convertida em embedding usando o mesmo provider de
   embeddings configurado para documentos. No ambiente local, isso normalmente
   chama o serviço/modelo de embedding disponível no container/local configurado
   em `OLLAMA_EMBEDDING_MODEL`.

   Depois, esse vetor é comparado com exemplos versionados em
   `backend/app/agent_runtime/intent_embeddings.py`.

   Exemplo:

   - exemplo versionado: “queria reservar amanhã”;
   - cliente: “dá para deixar um horário reservado para amanhã?”;
   - se a similaridade for alta e a margem contra a segunda intenção for boa,
     retorna `appointment_create_request`.

   A camada vetorial gera candidatos quando passa por:

   ```env
   INTENT_EMBEDDINGS_MIN_SIMILARITY=0.72
   INTENT_EMBEDDINGS_MARGIN=0.05
   ```

   Esses candidatos ainda competem no rerank final com o determinístico e com o
   LLM pequeno. Isso evita que uma frase parecida, mas pouco separada das demais,
   tome a decisão sozinha.

3. **LLM pequeno opcional**

   Ativado por:

   ```env
   INTENT_CLASSIFIER_ENABLED=true
   ```

   Usa `INTENT_CLASSIFIER_MODEL`, por exemplo `qwen3.5:4b`, para classificar a
   intenção por JSON. Ele não consulta RAG, não executa ações e não responde ao
   cliente. O prompt fixo pede somente:

   ```json
   {"intent":"...", "confidence":0.0}
   ```

   Se a confiança vier abaixo de `INTENT_CLASSIFIER_CONFIDENCE_THRESHOLD`, o
   resultado é ignorado. Se passar, vira candidato no rerank final.

4. **Rerank final**

   Os candidatos são comparados por score:

   ```text
   deterministic           → score interno
   intent embeddings       → similaridade semântica
   LLM pequeno             → confidence retornada no JSON
   ```

   Para vencer, o melhor candidato precisa passar por:

   ```env
   INTENT_DECISION_MIN_SCORE=0.70
   INTENT_DECISION_MARGIN=0.04
   ```

   Se o melhor candidato não tiver score suficiente ou ficar quase empatado com
   o segundo, o sistema volta para o fallback determinístico. A ideia é errar
   menos por impulso: quando a intenção está pouco clara, é melhor continuar
   conservador do que abrir uma capability errada.

## Como adicionar exemplos de intenção

Os exemplos ficam em:

```text
backend/app/agent_runtime/intent_embeddings.py
```

Para adicionar frases, inclua novos `IntentExample` no tuple
`INTENT_EXAMPLES`.

Exemplo:

```python
    IntentExample(
        AgentIntent.APPOINTMENT_CREATE_REQUEST,
        "gostaria de reservar um horário para amanhã",
    )
```

Depois reinicie o backend. Os embeddings dos exemplos são gerados em runtime e
ficam em cache de memória por combinação de URL/modelo/quantidade de exemplos.
Hoje eles não são persistidos no banco.

Regra prática: adicione poucas frases boas por intenção. Frases muito parecidas
ou ambíguas em intenções diferentes podem reduzir a margem e fazer a camada
vetorial recusar a decisão.

## O que acontece depois da intenção

Depois da intenção, o `Agent Runtime` tenta capabilities determinísticas.

Antes da agenda, alguns casos operacionais podem ser resolvidos imediatamente:

- `human_request`: chama atendimento humano direto;
- `agent_identity_question`: responde que é um assistente virtual não humano e
  explica que pode chamar um atendente se não conseguir ajudar.
- `business_info_question`: pergunta geral de negócio, como horário de
  funcionamento, endereço ou pagamento. Não pertence à skill de agenda e segue
  para Knowledge/RAG quando não houver draft ativo.
- `acknowledgement`: encerra uma resposta curta sem buscar conhecimento;
- `clarification_request`: pede ao cliente qual ponto ficou confuso, sem
  inventar um assunto a partir das fontes anteriores.

Hoje a principal é agenda:

- se o Agent tiver `appointments_enabled=true` e a mensagem fizer parte do
  fluxo de agenda, entra pela fachada
  `backend/app/scheduling/core.py`;
- a política de detecção/guardrail fica em
  `backend/app/scheduling/policy.py`;
- a extração determinística de data, horário, período, opção, confirmação,
  cancelamento e cortesia fica em `backend/app/scheduling/parser.py`;
- a resolução de entidades no rascunho fica em
  `backend/app/scheduling/resolver.py`;
- as respostas determinísticas ficam em
  `backend/app/scheduling/responses.py`;
- a criação real do Appointment a partir do rascunho fica em
  `backend/app/scheduling/confirmation.py`;
- o motor conversacional atual fica atrás dessa fachada em
  `backend/app/scheduling/conversation.py`;
- se `appointments_enabled=false` e a mensagem parecer uma operação de agenda,
  responde que não pode agendar naquele momento e chama humano;
- se a mensagem tiver cheiro de operação de agenda, ela fica bloqueada na
  capability de agenda e não pode cair no AI/RAG geral para simular reserva;
- se a intenção não for resolvida por agenda, segue para o AI Engine.

Quando uma camada resolve a mensagem, o fluxo não percorre as próximas camadas
de resposta. Exemplo: se a agenda responde com horários disponíveis, o AI Engine
geral não é chamado.

Agenda é tratada como operação transacional. O modelo principal pode explicar
informações da empresa, mas não deve afirmar que marcou, confirmou, reservou ou
alterou horário. Criação real exige `AppointmentDraft`, slot validado e
`Appointment` persistido pelo backend.

## Busca de conhecimento no AI Engine

O AI Engine fica em `backend/app/ai/engine.py`.

A ordem atual é:

1. **Resposta instantânea**

   Saudações, agradecimentos e despedidas podem ser respondidos sem busca nem
   modelo principal.

2. **Conhecimento estruturado**

   Fica em `backend/app/ai/retrieval.py`, função
   `search_structured_knowledge()`.

   Esta camada:

   - carrega Regras da empresa sempre;
   - ranqueia FAQ por correspondência lexical;
   - ranqueia Produtos por correspondência lexical;
   - ranqueia Serviços por correspondência lexical.

   FAQ, Produtos e Serviços não usam embeddings no MVP. Eles usam tokens,
   expansão simples de termos e sobreposição lexical.

   Exemplo:

   - cliente: “qual o horário de funcionamento?”;
   - tokens relevantes podem bater com FAQ “Qual é o horário de atendimento?”;
   - a FAQ vira evidência estruturada.

   Quando uma FAQ tem correspondência forte, o backend pode responder
   diretamente com a resposta cadastrada da FAQ antes de chamar o modelo
   principal. Isso reduz custo e evita que o LLM diga que não sabe mesmo quando
   a fonte certa foi recuperada.

3. **Documentos vetoriais**

   A busca vetorial em documentos só roda quando a busca estruturada não
   encontrou evidência suficiente.

   Fica em `search_documents()`.

   Esta camada:

   - gera embedding da pergunta do usuário;
   - compara com chunks indexados no PostgreSQL/pgvector;
   - retorna documentos acima de `AI_RETRIEVAL_MIN_SCORE`.

   Documentos precisam estar processados e indexados antes de entrarem nessa
   busca.

4. **Sem evidência**

   Se não houver FAQ, produto, serviço ou documento útil, o sistema não chama
   humano automaticamente em dúvidas comuns. Ele responde de forma segura e
   pergunta se o cliente quer atendimento humano.

   Exemplo:

   ```text
   Não encontrei essa informação com segurança nas minhas bases.
   Quer que eu chame um atendente humano para te ajudar com isso?
   ```

   Se o cliente confirmar com “sim”, “pode chamar” ou variações simples, a
   conversa é movida para atendimento humano.

   Se o cliente recusar com “não precisa”, “não quero” ou variações simples, o
   sistema registra a recusa e mantém a conversa aberta com a IA. Essa resposta
   não passa pela busca de conhecimento.

   Pedido explícito de humano continua sendo handoff direto.

## “RAG” significa o quê aqui?

No sentido amplo, RAG é todo o processo de recuperar conhecimento externo e
colocar no contexto do modelo.

No GuildBox, existem duas formas de retrieval:

- **retrieval estruturado lexical:** Regras, FAQ, Produtos e Serviços;
- **retrieval vetorial:** Documentos processados/indexados com embeddings.

Então, quando falamos “RAG vetorial”, estamos falando especificamente dos
documentos. Quando falamos “RAG” de forma ampla, podemos incluir também o
conhecimento estruturado que entra no prompt como evidência.

## Ordem prática de parada

O fluxo tenta evitar custo e confusão:

- se uma saudação simples resolve, para ali;
- se agenda resolve, para ali;
- se FAQ estruturada forte resolve, responde direto sem modelo;
- se outro conhecimento estruturado encontra evidência, não busca documentos;
- se documentos encontram evidência, monta prompt e chama o modelo principal;
- se nada encontra evidência, oferece chamar humano;
- se o cliente aceita a oferta ou pede humano explicitamente, chama humano;
- se houver falha técnica do provedor ou resposta inválida, chama humano por
  segurança.

## Onde mexer quando algo der errado

| Sintoma | Primeiro lugar para olhar |
| --- | --- |
| Classificou intenção errada | arquivos de intenção em `agent_runtime/` |
| Frase parecida não entra na intenção correta | adicionar exemplos em `intent_embeddings.py` |
| Agendamento iniciou quando era só dúvida | regras de intenção e `scheduling/conversation.py` |
| Pergunta sobre FAQ não achou resposta | `ai/retrieval.py`, tokens e conteúdo cadastrado em FAQ |
| Documento não aparece como fonte | status de processamento/indexação e `search_documents()` |
| Resposta chamou humano com fonte existente | `ai/validator.py` e fallback de FAQ direta |
| Modelo inventou ou respondeu sem base | `ai/context_builder.py` e regras do Agent |
