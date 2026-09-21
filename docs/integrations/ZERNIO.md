# GuildBox — Integração Zernio

Contrato canônico da Zernio como provedor de canais. A documentação oficial
vigente do fornecedor deve ser consultada antes de alterar chamadas externas.

## Papel de cada sistema

Zernio:

- autoriza e mantém contas externas;
- recebe e envia mensagens;
- emite webhooks e estados de entrega;
- informa saúde e necessidade de reconexão.

GuildBox:

- Companies, Users e permissões;
- Agents, conhecimento, IA e handoff;
- Customers, Conversations e Messages;
- histórico, outbox, auditoria e retenção;
- planos, créditos e interface do cliente.

A chave administrativa fica somente no backend. O cliente opera pela interface
GuildBox e não precisa de conta própria na Zernio.

## Modelo multiempresa

Uma organização administrativa Zernio atende todas as Companies:

```text
Organização GuildBox
├── Profile da Company A
│   ├── Instagram A
│   └── WhatsApp A
└── Profile da Company B
    ├── Instagram B
    └── WhatsApp B
```

Decisões vigentes:

- um Profile Zernio por Company;
- Profile provisionado sob demanda na primeira conexão;
- um Profile aceita uma conta de cada plataforma;
- dois Instagrams na mesma Company exigirão, no futuro, subunidades/Profiles;
- um webhook administrativo recebe eventos de todos os Profiles;
- `Company.zernio_profile_id` e `Channel.external_account_id` são vínculos
  exclusivamente server-side;
- nome legível do Profile não é identificador confiável;
- Profile obsoleto é validado e recriado antes de um novo OAuth.

O mesmo Instagram foi aceito em dois Profiles durante o piloto. Não bloquear
por `username`, pois ele é mutável. Se a Zernio expuser um ID nativo estável,
persistir `(platform, native_account_id)` com unicidade global.

## Conexão

1. Owner cria o Channel lógico;
2. Owner inicia `/channels/{id}/connection`;
3. backend cria ou recupera o Profile;
4. Zernio retorna a URL de autorização;
5. usuário autoriza a conta externa;
6. callback volta à GuildBox sem expor parâmetros externos;
7. webhook `account.connected` confirma o vínculo;
8. Owner consulta saúde e ativa o Channel.

Desconexão desativa o Channel, preserva histórico e exige confirmação.
`account.disconnected` marca necessidade de reconexão.

### Endpoints internos envolvidos

Todos os endpoints autenticados abaixo ficam sob o prefixo versionado
`/api/v1`.

| Endpoint | Quem usa | Finalidade |
|---|---|---|
| `POST /channels` | frontend GuildBox | cria o Channel lógico da empresa, ainda sem conta externa vinculada |
| `GET /channels` | frontend GuildBox | lista canais da Company autenticada |
| `GET /channels/{channel_id}` | frontend GuildBox | consulta estado do canal, conexão, agente e metadados normalizados |
| `POST /channels/{channel_id}/connection` | Owner pelo frontend | cria/reutiliza Profile Zernio e retorna `authorization_url` |
| `GET /channels/zernio/callback` | Zernio/OAuth | callback público que remove parâmetros externos e redireciona para o frontend |
| `POST /channels/{channel_id}/connection/health` | Owner pelo frontend | consulta saúde/token/permissões na Zernio e persiste estado normalizado |
| `POST /channels/{channel_id}/connection/disconnect` | Owner pelo frontend | desconecta a conta externa com confirmação explícita |
| `PATCH /channels/{channel_id}` | Owner pelo frontend | renomeia ou ativa/desativa o Channel interno |
| `DELETE /channels/{channel_id}` | Owner pelo frontend | remove o registro interno; não deve ser confundido com desconexão externa |
| `POST /webhooks/zernio` | Zernio | entrada pública assinada para eventos de conta, mensagens e entrega |

O frontend nunca chama `/webhooks/zernio` e nunca recebe API key, segredo,
Profile ID ou IDs externos sensíveis.

### Arquivos principais no backend

| Arquivo | Responsabilidade |
|---|---|
| `backend/app/channels/router.py` | fronteira HTTP autenticada para gestão de canais e callback OAuth |
| `backend/app/channels/connections.py` | orquestra Profile, OAuth, saúde, desconexão e erros públicos |
| `backend/app/channels/adapters/zernio_connections.py` | cliente HTTP restrito ao ciclo de conexão/saúde |
| `backend/app/channels/webhook_router.py` | fronteira pública do webhook, assinatura, replay e ACK |
| `backend/app/channels/adapters/zernio.py` | normalização dos payloads inbound/status/account e ingestão segura |
| `backend/app/channels/adapters/zernio_delivery.py` | adapter HTTP de saída para envio real |
| `backend/app/conversations/outbox.py` | persistência antes da rede, autorização, dispatch, retry e status |
| `backend/app/core/config.py` | variáveis de ambiente e travas de entrega |

### Variáveis de ambiente

| Variável | Obrigatória para | Observação |
|---|---|---|
| `ZERNIO_API_KEY` | conexão, saúde e envio real | fica somente no backend |
| `ZERNIO_BASE_URL` | conexão e envio | default: `https://zernio.com/api/v1` |
| `ZERNIO_CONNECT_CALLBACK_URL` | OAuth/conexão | URL pública base do callback, normalmente via domínio ou ngrok em dev |
| `ZERNIO_WEBHOOK_SECRET` | webhook inbound | usado no HMAC do corpo bruto |
| `ZERNIO_WEBHOOK_MAX_BODY_BYTES` | webhook inbound | limite defensivo de payload |
| `ZERNIO_TIMEOUT_SECONDS` | chamadas externas | timeout do cliente HTTP |
| `CHANNEL_DELIVERY_MODE` | entrega de mensagens | `disabled`, `simulated`, `zernio_manual` ou `zernio_auto` |
| `ZERNIO_SEND_ENABLED` | envio real | segunda trava obrigatória para `zernio_manual` e `zernio_auto` |

Em desenvolvimento local, o endpoint cadastrado no dashboard Zernio deve apontar
para:

```text
https://SEU-TUNEL/api/v1/webhooks/zernio
```

E o callback de conexão deve usar:

```text
https://SEU-TUNEL/api/v1/channels/zernio/callback
```

## Webhook

Endpoint único:

```text
POST /api/v1/webhooks/zernio
```

Proteções:

- HMAC do corpo bruto com `ZERNIO_WEBHOOK_SECRET`;
- limite de payload;
- anti-replay e deduplicação persistida;
- resolução da Company por Profile/Account já armazenado;
- nenhuma confiança em tenant enviado pelo payload;
- resposta HTTP rápida;
- processamento completo em worker.

Eventos cobertos:

- `account.connected`;
- `account.disconnected`;
- `message.received`;
- `message.sent`;
- `message.delivered`;
- `message.read`;
- `message.failed`.

A assinatura desses eventos precisa continuar cadastrada no dashboard Zernio
do ambiente correspondente.

### Contrato mínimo esperado dos eventos

O sistema não usa o payload bruto como modelo interno. Cada evento é primeiro
normalizado pelo adapter. Para mensagens recebidas, o que importa é:

- ID único do evento;
- nome do evento;
- plataforma;
- Profile/Account capaz de resolver a Company/Channel;
- ID externo da mensagem;
- direção da mensagem;
- texto e anexos suportados;
- remetente, incluindo nome e identificador externo quando vierem no payload.

Para eventos de entrega, o sistema tenta reconciliar pelo ID externo da mensagem
e atualiza o estado do outbox/mensagem sem duplicar conteúdo.

## Entrada e saída

```text
Zernio → webhook → persistência/deduplicação → worker
       → Company/Channel/Agent → IA ou handoff
       → Message + outbox → adapter Zernio → recibos
```

Outbound é persistido antes da rede. O worker aplica lease, retry, backoff,
dead-letter e reconciliação de eventos fora de ordem.

Modos:

| `CHANNEL_DELIVERY_MODE` | Comportamento |
|---|---|
| `disabled` | não entrega |
| `simulated` | recibo local sem rede |
| `zernio_manual` | entrega real após autorização individual |
| `zernio_auto` | entrega real automática |

`ZERNIO_SEND_ENABLED=true` é uma segunda trava para modos reais. Frontend não
altera essas flags.

### Como a entrega real acontece

1. A IA ou atendente humano gera uma resposta;
2. a resposta é persistida como `Message`;
3. um job de outbox é criado antes de qualquer chamada externa;
4. o modo `CHANNEL_DELIVERY_MODE` decide se a entrega é simulada, manual ou
   automática;
5. `ZERNIO_SEND_ENABLED` precisa estar ativo para qualquer envio real;
6. o adapter `zernio_delivery.py` chama a Zernio;
7. recibos e webhooks posteriores atualizam o estado final.

No modo `zernio_manual`, cada item precisa ser autorizado pela operação. No modo
`zernio_auto`, o sistema envia automaticamente depois que a resposta interna foi
persistida e validada.

## Segurança e continuidade

- API key, tokens e IDs externos nunca chegam ao frontend;
- logs não registram segredos, URLs OAuth ou payloads sensíveis completos;
- callbacks e estado de conexão são validados contra troca de tenant;
- modelos internos não dependem diretamente dos schemas Zernio;
- falhas externas ficam visíveis no outbox;
- conta desconectada oferece reconexão;
- adapter permite substituir o fornecedor sem reescrever IA e conversas;
- DPA, subprocessadores, retenção e incidentes devem ser revistos antes da
  produção.

## Estado

Pronto:

- adapter de entrada e saída;
- webhook assinado;
- Inbox real do Instagram;
- conexão, callback, saúde, desconexão e reconexão;
- Profile por Company;
- envio manual e automático;
- eventos de entrega e reconciliação;
- primeiro fluxo real inbound/outbound validado.

Pendente:

- configuração da automação pela interface;
- drainer e alertas periódicos;
- WhatsApp;
- anexos e backfill inicial;
- operação financeira e runbook de produção.

## Modelo comercial planejado

Basic, ainda sem bloqueio técnico:

- 1 Instagram;
- 1 WhatsApp;
- mensalidade de referência: R$ 200–250 por empresa;
- créditos de IA cobrados separadamente.

Uma referência inicial é markup de 20% sobre o custo de IA. Markup de 20% não é
margem bruta de 20%: para margem bruta de 20%, `preço = custo / 0,8`.

Antes da monetização, considerar impostos, câmbio, Stripe, retries, embeddings
e reserva operacional. O cliente vê créditos, não tokens. Compras, reservas,
consumos e estornos exigirão ledger imutável.

Preços da Zernio, Meta e IA não devem ser codificados como constantes
permanentes.

## Decisões futuras

- preço e margem definitivos;
- pacotes e validade dos créditos;
- política de templates e custos do WhatsApp;
- múltiplas unidades/Profiles;
- anexos do MVP;
- retenção e offboarding;
- critérios comerciais de suspensão sem apagar dados.
