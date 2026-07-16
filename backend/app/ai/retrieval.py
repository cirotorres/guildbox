"""Consulta ao conhecimento (Etapa 6 do doc 03 — AI Engine).

Nem toda pergunta exige IA. Sempre que existir uma fonte estruturada mais
confiável, ela é priorizada sobre busca vetorial:

    Produtos   -> tabela estruturada
    Horários   -> configuração da Company
    FAQ        -> perguntas cadastradas
    Documentos -> busca vetorial (último recurso)

Implementação pendente. Definido aqui para fixar a ordem de prioridade.
"""
