"""AI Engine — orquestra o fluxo de atendimento (doc 03).

Coordena, em ordem, as etapas definidas no documento:

    identificar empresa -> canal -> agente ativo -> disponibilidade ->
    cliente -> consultar conhecimento -> construir contexto -> executar
    modelo -> validar resposta -> responder -> registrar histórico

O engine apenas ORQUESTRA; cada responsabilidade vive em seu módulo
(retrieval, context_builder, provider, validator). O isolamento Multi-Tenant
é obrigatório: o engine nunca acessa dados de outra empresa.

Implementação pendente — provavelmente disparado a partir de um worker
(doc 02: a API não executa tarefas pesadas diretamente).
"""
