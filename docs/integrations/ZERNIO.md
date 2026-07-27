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

