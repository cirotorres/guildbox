"""Schemas Pydantic do módulo companies.

Separação importante:
  - schemas de ENTRADA validam o que chega da API;
  - schemas de SAÍDA definem o que expomos — nunca incluem password_hash.
"""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.billing.plans import Plan
from app.companies.models import InvitationStatus, UserRole


class SignupRequest(BaseModel):
    """Dados para criar uma conta.

    Uma conta nasce com a empresa e o seu Owner juntos (BR-001/002). Por isso
    o signup recebe, de uma vez, o nome da empresa e os dados do dono.
    """

    company_name: str = Field(min_length=1, max_length=255)
    owner_name: str = Field(min_length=1, max_length=255)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class UserOut(BaseModel):
    """Representação pública de um usuário. Sem credenciais."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: uuid.UUID
    name: str
    email: EmailStr
    role: UserRole
    created_at: datetime


class CompanyOut(BaseModel):
    """Representação pública de uma empresa."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    plan: Plan
    created_at: datetime


class CompanyUpdate(BaseModel):
    """Edição da empresa (Owner). No MVP só o nome é editável.

    Trocar de plano é assunto de billing/pagamento (fase futura), não um campo
    de PATCH livre — por isso não aparece aqui.
    """

    name: str = Field(min_length=1, max_length=255)


class InvitationCreate(BaseModel):
    """Dados para o Owner convidar um colaborador."""

    email: EmailStr


class InvitationOut(BaseModel):
    """Representação pública de um convite. Nunca expõe o token.

    O token é o segredo do link e trafega apenas pelo e-mail; devolvê-lo pela
    API permitiria burlar o convite sem acesso à caixa de entrada.
    """

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    status: InvitationStatus
    expires_at: datetime
    created_at: datetime


class InvitationInfo(BaseModel):
    """Dados públicos exibidos ao abrir o link do convite (pré-cadastro).

    Mostra ao convidado para qual e-mail e empresa o convite foi feito, sem
    exigir autenticação.
    """

    email: EmailStr
    company_name: str


class AcceptInvitationRequest(BaseModel):
    """Cadastro do Operator a partir de um convite válido.

    A role não é informada: é sempre operator (definida pelo servidor). O
    convidado só escolhe nome e senha.
    """

    token: str = Field(min_length=1)
    name: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=8, max_length=128)
