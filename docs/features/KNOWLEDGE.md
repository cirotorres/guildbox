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

Pendente:

- S3/R2;
- limites comerciais;
- retenção e restauração;
- simplificação visual do processo;
- novos formatos somente após necessidade validada.
