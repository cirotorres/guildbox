# GuildBox — Conhecimento e documentos

## Modelo

Uma Knowledge Base pertence à Company e pode conter:

- regras;
- FAQ;
- produtos;
- serviços;
- documentos CSV/XLSX.

Agents consultam somente Bases ativas explicitamente associadas. Produtos e
serviços são conhecimento estruturado; documentos complementam a resposta via
retrieval.

## Como o Agent usa cada tipo

- Regras entram como instruções confiáveis da empresa no contexto do Agent.
- FAQ entra como evidência estruturada. Quando o modelo admite falta de
  informação, mas existe uma FAQ com correspondência forte, o backend responde
  com a resposta cadastrada da FAQ para evitar handoff indevido.
- Produtos entram como catálogo estruturado para dúvidas sobre itens, preço,
  indicação, disponibilidade e observações.
- Serviços entram como catálogo estruturado e também podem alimentar o fluxo de
  agendamento quando marcados como agendáveis.
- Documentos entram no RAG vetorial somente depois de processar e indexar.

FAQ, Produtos e Serviços não dependem de embeddings. Documentos são a camada
vetorial do MVP.

O fluxo completo de intenção, ordem de parada e quando a busca estruturada cede
lugar aos documentos vetoriais está descrito em
`docs/features/CONVERSATION_FLOW.md`.

A evolução planejada para tornar o Agent mais natural e menos dependente de
cadastro manual perfeito está registrada em
`docs/features/KNOWLEDGE_ONBOARDING_AND_RAG.md`. Ela propõe um onboarding guiado
que preenche Perfil, FAQ, Regras, Produtos, Serviços e fontes semânticas antes
do atendimento real.

## Kit mínimo de entrada da empresa

Toda Company que quiser um Agent com boa comunicação deve cadastrar uma Base com
informações institucionais antes de ativar o atendimento real. No MVP, isso pode
ser feito com Regras, FAQ, Produtos, Serviços e documentos CSV/XLSX.

### Obrigatório para boa resposta inicial

1. Perfil institucional em FAQ:

   - “Quem é a empresa?”
   - “O que a empresa oferece?”
   - “Com o que vocês trabalham?”
   - “Qual é o diferencial ou estilo de atendimento?”

2. Dados básicos em FAQ:

   - endereço/unidade;
   - horário de atendimento;
   - formas de pagamento;
   - canais de contato;
   - políticas de atraso, cancelamento, garantia ou troca, quando existirem.

3. Regras de atendimento:

   - tom desejado;
   - o que o Agent pode e não pode prometer;
   - quando chamar atendimento humano;
   - limites de preço, agenda, prazos e exceções.

4. Catálogo:

   - Serviços com descrição, preço, duração e se exigem agendamento;
   - Produtos com descrição, preço, disponibilidade e observações.

### Arquivos recomendados

Para testes simples, CSV é suficiente. Sugestões:

```text
perfil_empresa.csv
faq.csv
servicos.csv
produtos.csv
politicas.csv
```

`perfil_empresa.csv` pode ter colunas:

```csv
tema,pergunta,resposta
identidade,Quem é a empresa?,"A empresa é..."
oferta,O que vocês oferecem?,"Oferecemos..."
diferencial,Qual é o diferencial?,"Nosso atendimento..."
```

`faq.csv` pode ter:

```csv
pergunta,resposta,categoria
Qual é o endereço?,...
Qual é o horário de atendimento?,...
Quais formas de pagamento são aceitas?,...
```

`servicos.csv` pode ter:

```csv
servico,categoria,preco,duracao_minutos,descricao,observacoes
```

`produtos.csv` pode ter:

```csv
produto,categoria,preco,sku,unidade,descricao,indicacao
```

### Regra prática

Se a empresa não cadastrou “quem somos / o que oferecemos / como atendemos”, o
Agent pode saber responder preços e serviços específicos, mas falhar em perguntas
abertas como “me fala mais sobre a empresa”. Essas perguntas precisam de uma
fonte institucional explícita.

## Documentos do MVP

Formatos:

- `.csv` UTF-8, separado por vírgula ou ponto e vírgula;
- `.xlsx` sem macros.

Limites técnicos:

- 10 MB;
- 50.000 linhas;
- 20 planilhas.

PDF, imagens, áudio, `.xls`, `.xlsm` e `.ods` permanecem fora do MVP. Esses
limites são de segurança, não franquias comerciais.

## Ciclo

```text
upload → processamento → preview → indexação → retrieval
```

### Processar

O worker:

- valida e interpreta o arquivo;
- normaliza cabeçalhos e tipos;
- conta planilhas, linhas e colunas;
- gera preview e conteúdo intermediário;
- registra erro controlado quando necessário.

### Indexar

O worker:

- divide conteúdo em chunks rastreáveis;
- gera embeddings;
- persiste vetores no pgvector;
- torna o documento consultável pelos Agents permitidos.

Na interface, o usuário não precisa compreender embeddings. O fluxo futuro pode
apresentar ambas as fases como “Preparando conhecimento”, preservando estados
técnicos no backend.

## Estados

- upload/processamento: `uploaded`, `queued`, `processing`, `ready`, `failed`,
  `archived`;
- indexação possui estado próprio para não confundir arquivo legível com
  conhecimento vetorial disponível.

Arquivamento é lógico. Retenção, restauração e exclusão física continuam
pendentes.

## Segurança

- Company sempre derivada da autenticação;
- Owner administra; Operator possui leitura conforme endpoint;
- extensão, MIME, tamanho e estrutura são validados;
- nome original é metadado não confiável;
- chave de storage usa IDs internos e prefixo por Company;
- documento é dado, nunca instrução de sistema;
- ausência de evidência suficiente gera handoff;
- fonte identifica Base, arquivo, planilha e intervalo de linhas.

## Armazenamento e modelos

Desenvolvimento:

- arquivo e conteúdo intermediário em `local-documents/`, ignorado pelo Git;
- embeddings pelo `embeddinggemma` local;
- vetores no PostgreSQL/pgvector.

Produção:

- storage deverá migrar para S3/R2;
- modelo e dimensão do embedding precisam permanecer compatíveis com o índice.

## Estado

Concluído:

- CRUD de Bases e conteúdo estruturado;
- upload, processamento, reprocessamento e preview;
- chunks, embeddings e indexação;
- busca semântica isolada por Company/Base/Agent;
- fontes e fallback seguro no Playground e pipeline.
- schema backend inicial de onboarding guiado;
- preview e publicação de onboarding em Regras, FAQ, Produtos e Serviços.

Pendente:

- S3/R2;
- limites comerciais;
- retenção e restauração;
- simplificação visual do processo;
- interface do onboarding guiado de conhecimento;
- indexação semântica de FAQ, Regras, Produtos e Serviços;
- respostas mais naturais usando fontes estruturadas como contexto do modelo;
- novos formatos somente após necessidade validada.
