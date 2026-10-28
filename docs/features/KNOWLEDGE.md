# GuildBox — Conhecimento e documentos

## Modelo

O conhecimento tem três destinos (spec 0003):

1. **Perfil da Empresa** (`company_profiles`, 1:1 com a Company): nome,
   segmento, descrição, ofertas, diferenciais, o que não atende, endereço,
   referência, horário, feriados, pagamento, acesso e contatos. Não pertence a
   nenhuma Base e chega a **todos** os Agents da Company.
2. **Bases de Conhecimento**, com políticas visíveis ao cliente, FAQ,
   produtos, serviços e documentos CSV/XLSX.
3. **Comportamento do Agent** (no próprio Agent): tom, emojis, identificação,
   quando chamar humano, assuntos proibidos e o que nunca prometer.

Uma Knowledge Base pertence à Company e pode conter:

- políticas (cancelamento, reagendamento, trocas, garantia, atraso,
  pagamento, outras);
- FAQ;
- produtos;
- serviços;
- documentos CSV/XLSX.

Agents consultam somente Bases ativas explicitamente associadas. Cada Company
tem no máximo uma **Base principal** (`is_primary`), onde o Perfil é indexado.
Produtos e serviços são conhecimento estruturado; documentos complementam a
resposta via retrieval.

Refinamento por Agent fica no Agent: `profile_extra_context` acrescenta um fato
que só aquele Agent conhece (ex.: "atendo somente a unidade Aldeota") e
`profile_excluded_fields` lista campos do Perfil que ele não deve usar. Nenhum
dos dois altera o Perfil.

## Como o Agent usa cada tipo

- O Perfil da Empresa entra como evidência (`company_profile`), em até quatro
  seções (identidade, localização, atendimento, pagamento), por busca
  semântica e lexical, sempre com o texto atual e sem os campos excluídos pelo
  Agent.
- Políticas são fontes legítimas de resposta e entram como evidência do turno
  (spec 0005), com prioridade no desempate.
- O comportamento do Agent entra no `system`, no bloco [FUNCIONÁRIO] (uso de
  emojis, identificação, quando chamar um atendente, assuntos proibidos, nunca
  prometer, regras livres), seguido do complemento deste funcionário e da
  Ficha da Empresa.
- FAQ entra como evidência estruturada e o modelo sempre escreve a resposta;
  a FAQ literal só é usada quando o provedor de IA está indisponível.
- **Catálogo como consulta (spec 0006):** produtos e serviços são lidos da
  tabela por `knowledge/catalog_lookup.py::lookup` (trigram `pg_trgm` + ILIKE,
  com embedding só como complemento; filtros por tipo, categoria, faixa de
  preço e disponibilidade; ordenação por relevância ou preço). Quando o
  planner decide a rota `catalog`, a consulta sai só da `catalog_query` dele
  (sem payload, lista neutra por nome; a interpretação por regras
  `query_from_message` da 0006 foi removida), e o modelo recebe o bloco `CATÁLOGO CONSULTADO (JSON, dados
  confiáveis da tabela)` e a instrução de usar só esse bloco para preço,
  duração e disponibilidade. O índice semântico e o excerpt lexical de
  produto/serviço levam só tipo, nome, categoria, descrição e observações:
  **preço, disponibilidade, duração, SKU e unidade nunca saem de texto
  embedado**. A única formatação de preço é `knowledge/pricing.py::format_price`
  (`R$ 45,00`, `a partir de R$ 45,00`, `sob consulta`).
- Serviços agendáveis também alimentam a agenda V2, que lê o catálogo pelo
  mesmo `lookup`.
- Documentos entram no RAG vetorial somente depois de processar e indexar.

FAQ, Produtos e Serviços não dependem de embeddings para funcionar; o índice
semântico estruturado melhora a busca e é **atualizado automaticamente** por um
worker depois de cada alteração (spec 0007). Enquanto isso a Base mostra
"Atualizando conhecimento…" e as respostas usam a busca por palavras; uma
falha aparece na Base com "Tentar novamente", e uma atualização travada é
retomada sozinha. Documentos são a camada vetorial de arquivos.

O fluxo completo de intenção, ordem de parada e quando a busca estruturada cede
lugar aos documentos vetoriais está descrito em
`docs/features/CONVERSATION_FLOW.md`.

A evolução planejada para tornar o Agent mais natural e menos dependente de
cadastro manual perfeito está registrada em
`docs/features/KNOWLEDGE_ONBOARDING_AND_RAG.md`. Ela propõe um onboarding guiado
que preenche Perfil, Políticas, FAQ, Produtos, Serviços e fontes semânticas
antes do atendimento real.

## Kit mínimo de entrada da empresa

Toda Company que quiser um Agent com boa comunicação deve preencher o Perfil da
Empresa e uma Base com políticas e catálogo antes de ativar o atendimento real.
O onboarding guiado (aba Onboarding da Base) faz isso de uma vez.

### Obrigatório para boa resposta inicial

1. Perfil da Empresa (Configurações ou onboarding):

   - nome, segmento, descrição curta e principais ofertas;
   - diferenciais e o que a empresa não atende;
   - endereço/unidade, horário de atendimento, formas de pagamento e
     contatos oficiais.

2. Políticas na Base: atraso, cancelamento, reagendamento, garantia ou troca,
   quando existirem.

3. Comportamento de cada Funcionário (formulário do Agent):

   - tom e uso de emojis;
   - o que o Agent nunca deve prometer e assuntos que não responde;
   - quando chamar atendimento humano.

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
- reindexação automática do conhecimento estruturado com recuperação de
  falhas (spec 0007);
- preview e publicação de onboarding no Perfil da Empresa, Políticas, FAQ,
  Produtos e Serviços (template v2 com destinos executáveis);
- Perfil da Empresa, políticas visíveis ao cliente, Base principal e
  comportamento/refinamento por Agent (spec 0003).

Pendente:

- S3/R2;
- limites comerciais;
- retenção e restauração;
- simplificação visual do processo;
- interface do onboarding guiado de conhecimento;
- busca por palavras quando o índice semântico ainda não foi atualizado;
- respostas mais naturais usando fontes estruturadas como contexto do modelo;
- novos formatos somente após necessidade validada.
