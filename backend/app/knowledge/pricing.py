"""Formatação única de preço do catálogo em pt-BR (spec 0006)."""

from decimal import Decimal


def format_price(mode: str, amount: Decimal | float | int | str | None, currency: str) -> str:
    """`R$ 45,00`, `a partir de R$ 45,00` ou `sob consulta`."""
    if str(mode) == "on_request" or amount in (None, ""):
        return "sob consulta"
    value = Decimal(str(amount)).quantize(Decimal("0.01"))
    digits = f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    symbol = "R$" if currency.upper() == "BRL" else currency.upper()
    prefix = "a partir de " if str(mode) == "starting_at" else ""
    return f"{prefix}{symbol} {digits}"
