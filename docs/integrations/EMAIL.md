# GuildBox — E-mail transacional e Resend

> Registro de arquitetura e segurança. As funcionalidades adicionais do Resend
> ainda serão planejadas antes da implementação.

## Estado atual

O backend já possui uma fronteira única de envio em `core/email.py`. Convites
de Operator e recuperação de senha usam essa abstração:

- sem `RESEND_API_KEY`, o ambiente local usa `ConsoleEmailSender` e não acessa
  a internet;
- com `RESEND_API_KEY`, o backend usa `ResendEmailSender`;
- o remetente é configurado por `EMAIL_FROM`;
- módulos de negócio não conhecem a API do Resend diretamente.

Portanto, o envio transacional básico já está preparado. Preencher uma chave
válida e um remetente verificado será suficiente para ativá-lo no ambiente
correspondente.

## Variáveis preparadas

- `RESEND_API_KEY`: autenticação do envio, somente no servidor;
- `EMAIL_FROM`: remetente verificado usado nos e-mails;
- `RESEND_WEBHOOK_SECRET`: reservado para validação futura de webhooks;
- `EMAIL_REPLY_TO`: reservado para a futura política de respostas;
- `FRONTEND_URL`: base dos links de convite e redefinição de senha.

As duas variáveis reservadas não alteram o comportamento atual. Outras
configurações só deverão ser adicionadas quando houver uma funcionalidade e um
contrato definidos, evitando segredos e opções sem uso.

## Possibilidades futuras

- confirmação de e-mail no cadastro;
- avisos operacionais e de segurança;
- acompanhamento de entrega, rejeição e bounce por webhook;
- templates versionados por tipo de mensagem;
- preferências de notificação por usuário;
- processamento assíncrono com tentativas controladas para mensagens que não
  sejam credenciais urgentes.

## Proteções obrigatórias

- chaves e segredos nunca entram no frontend, banco ou logs;
- produção deve usar secrets do ambiente, não valores versionados;
- webhooks deverão validar assinatura antes de processar qualquer evento;
- eventos deverão ser idempotentes para tolerar reenvios;
- payloads e logs não deverão registrar links com tokens de convite ou senha;
- falhas de recuperação de senha continuarão sem revelar se o e-mail existe;
- domínio e remetente deverão estar verificados antes da ativação em produção;
- retenção de eventos e dados pessoais deverá ser definida antes de armazenar
  respostas do provedor.

## Decisões pendentes

- quais mensagens além de convite e recuperação serão enviadas;
- quais eventos do provedor interessam ao produto;
- política de `reply-to` e caixa responsável pelas respostas;
- uso de templates locais ou gerenciados externamente;
- estratégia de fila, repetição, alertas e limites de envio;
- política de consentimento e cancelamento para mensagens não transacionais.
