"""Extractor opcional de parâmetros de agenda."""

from datetime import date

from app.ai.provider import AICompletion, AICompletionUsage
from app.core.config import get_settings
from app.scheduling import extractor


class FakeExtractorProvider:
    def __init__(self, content: str) -> None:
        self.content = content
        self.prompts: list[str] = []

    def complete(self, context: str) -> AICompletion:
        self.prompts.append(context)
        return AICompletion(
            content=self.content,
            provider="fake",
            model="fake-extractor",
            usage=AICompletionUsage(input_tokens=10, output_tokens=10, total_tokens=20),
        )


def test_appointment_extractor_parses_valid_json(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "appointment_extractor_enabled", True)
    monkeypatch.setattr(settings, "appointment_extractor_confidence_threshold", 0.70)
    provider = FakeExtractorProvider(
        """
        {
          "action": "create",
          "service_text": "corte masculino",
          "date_text": "30/07/2026",
          "time_text": "15h",
          "period": "tarde",
          "professional_text": null,
          "no_professional_preference": true,
          "confirmation": false,
          "cancel": false,
          "confidence": 0.91
        }
        """
    )
    monkeypatch.setattr(
        extractor,
        "build_appointment_extractor_provider",
        lambda _settings: provider,
    )

    suggestion = extractor.extract_appointment_parameters(
        "Queria passar no fim do mês depois do almoço.",
        today=date(2026, 7, 29),
        settings=settings,
    )

    assert suggestion is not None
    assert suggestion.action == "create"
    assert suggestion.service_text == "corte masculino"
    assert suggestion.date_text == "30/07/2026"
    assert suggestion.time_text == "15h"
    assert suggestion.no_professional_preference is True
    assert "Hoje é 2026-07-29" in provider.prompts[0]


def test_appointment_extractor_ignores_low_confidence(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "appointment_extractor_enabled", True)
    monkeypatch.setattr(settings, "appointment_extractor_confidence_threshold", 0.70)
    monkeypatch.setattr(
        extractor,
        "build_appointment_extractor_provider",
        lambda _settings: FakeExtractorProvider(
            '{"action":"create","confidence":0.2}'
        ),
    )

    suggestion = extractor.extract_appointment_parameters(
        "talvez eu marque algo",
        today=date(2026, 7, 29),
        settings=settings,
    )

    assert suggestion is None


def test_suggestion_to_text_keeps_model_without_authority() -> None:
    suggestion = extractor.AppointmentExtractionSuggestion(
        action="create",
        service_text="reunião inicial",
        date_text="amanhã",
        time_text="15h",
        no_professional_preference=True,
        confirmation=True,
        confidence=0.9,
    )

    text = extractor.suggestion_to_text(suggestion)

    assert "reunião inicial" in text
    assert "amanhã" in text
    assert "pode confirmar" in text
    assert "sem preferencia por profissional" in text
