"""Schemas do fluxo de autenticação."""

from pydantic import BaseModel, EmailStr, Field

from app.companies.schemas import CompanyOut, UserOut


class TokenResponse(BaseModel):
    """Resposta padrão de emissão de token (formato OAuth2 bearer)."""

    access_token: str
    token_type: str = "bearer"


class SignupResponse(BaseModel):
    """Retorno do cadastro: a conta criada + o token já emitido.

    Devolver o token no signup evita um segundo round-trip de login logo
    após o cadastro (melhor experiência — doc 00).
    """

    company: CompanyOut
    user: UserOut
    access_token: str
    token_type: str = "bearer"


class AcceptInvitationResponse(BaseModel):
    """Retorno do aceite de convite: o Operator criado + o token (auto-login).

    Mesmo racional do signup — o convidado já entra logado.
    """

    user: UserOut
    access_token: str
    token_type: str = "bearer"


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ForgotPasswordResponse(BaseModel):
    detail: str


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=32, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class ResetPasswordResponse(BaseModel):
    detail: str
