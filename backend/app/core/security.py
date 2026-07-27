"""Primitivas de segurança: hash de senha e emissão/validação de JWT.

Isolar isto em um único módulo permite trocar o algoritmo de hash ou a
estratégia de token sem tocar nas regras de negócio.
"""

import secrets
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import Any

import bcrypt
from jose import JWTError, jwt

from app.core.config import get_settings

settings = get_settings()

# O bcrypt considera apenas os primeiros 72 bytes da senha. Truncamos de forma
# explícita para evitar erro com senhas longas; senhas reais são bem menores.
_BCRYPT_MAX_BYTES = 72


def _to_bcrypt_bytes(plain_password: str) -> bytes:
    return plain_password.encode("utf-8")[:_BCRYPT_MAX_BYTES]


def hash_password(plain_password: str) -> str:
    hashed = bcrypt.hashpw(_to_bcrypt_bytes(plain_password), bcrypt.gensalt())
    return hashed.decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(
        _to_bcrypt_bytes(plain_password), hashed_password.encode("utf-8")
    )


def generate_invitation_token() -> str:
    """Gera um token opaco e imprevisível para links de convite.

    `token_urlsafe(32)` produz ~43 caracteres seguros para URL, com entropia
    suficiente para não ser adivinhável. Fica aqui para manter toda geração de
    segredos centralizada em um único módulo.
    """
    return secrets.token_urlsafe(32)


def generate_password_reset_token() -> str:
    """Gera a credencial de uso único enviada apenas por e-mail."""
    return secrets.token_urlsafe(32)


def hash_password_reset_token(token: str) -> str:
    """Transforma o token em digest; o segredo original nunca vai ao banco."""
    return sha256(token.encode("utf-8")).hexdigest()


def create_access_token(subject: str, extra_claims: dict[str, Any] | None = None) -> str:
    """Gera um JWT de acesso. `subject` normalmente é o id do usuário."""
    expire = datetime.now(UTC) + timedelta(
        minutes=settings.jwt_access_token_expire_minutes
    )
    payload: dict[str, Any] = {"sub": subject, "exp": expire}
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(
        payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm
    )


def decode_access_token(token: str) -> dict[str, Any] | None:
    """Valida e decodifica um JWT. Retorna None se for inválido/expirado."""
    try:
        return jwt.decode(
            token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm]
        )
    except JWTError:
        return None
