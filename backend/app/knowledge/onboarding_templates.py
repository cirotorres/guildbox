"""Templates editáveis do onboarding de conhecimento.

Para alterar perguntas/categorias do onboarding, edite os arquivos JSON em:

`backend/app/knowledge/onboarding_templates/*.json`

Cada pergunta precisa manter um `code` estável, pois ele é usado para mapear
respostas, preview e publicações. A partir do v2, cada pergunta declara um
`target` executável (Perfil da Empresa, Agent, Knowledge ou catálogo) e cada
seção um `scope` (`company` ou `agent`); o preview e a publicação seguem esses
destinos.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.agents.schemas import AGENT_BEHAVIOR_FIELDS
from app.companies.profile import PROFILE_FIELDS
from app.knowledge.models import PolicyCategory


class OnboardingQuestionOption(BaseModel):
    value: str
    label: str


class OnboardingTarget(BaseModel):
    """Destino executável de uma resposta do onboarding."""

    type: Literal["company_profile", "agent", "knowledge", "catalog"]
    field: str | None = None
    kind: str | None = None
    category: str | None = None

    @model_validator(mode="after")
    def validate_destination(self):
        if self.type == "company_profile":
            if self.field not in PROFILE_FIELDS:
                raise ValueError(f"Campo do Perfil inexistente: {self.field}.")
        elif self.type == "agent":
            if self.field not in AGENT_BEHAVIOR_FIELDS:
                raise ValueError(f"Campo de comportamento do Agent inexistente: {self.field}.")
        elif self.type == "knowledge":
            if self.kind not in {"faq", "policy"}:
                raise ValueError(f"Tipo de Knowledge inválido para o onboarding: {self.kind}.")
            if self.kind == "policy" and self.category not in set(PolicyCategory):
                raise ValueError(f"Categoria de política inexistente: {self.category}.")
        elif self.kind not in {"service", "product"}:
            raise ValueError(f"Tipo de catálogo inválido: {self.kind}.")
        return self


class OnboardingQuestionDefinition(BaseModel):
    code: str = Field(min_length=1, max_length=160)
    label: str = Field(min_length=1, max_length=255)
    help_text: str | None = None
    type: str = Field(min_length=1, max_length=40)
    required: bool = False
    max_length: int | None = Field(default=None, gt=0)
    max_items: int | None = Field(default=None, gt=0)
    placeholder: str | None = None
    options: list[OnboardingQuestionOption] = Field(default_factory=list)
    # `destinations` é descritivo e só existe no v1; o v2 usa `target`.
    destinations: list[str] = Field(default_factory=list)
    target: OnboardingTarget | None = None


class OnboardingSectionDefinition(BaseModel):
    code: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=255)
    description: str | None = None
    scope: Literal["company", "agent"] = "company"
    questions: list[OnboardingQuestionDefinition] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_unique_questions(self):
        codes = [question.code for question in self.questions]
        if len(codes) != len(set(codes)):
            raise ValueError(f"Seção {self.code} possui perguntas duplicadas.")
        for question in self.questions:
            if question.target is None:
                continue
            if (question.target.type == "agent") != (self.scope == "agent"):
                raise ValueError(
                    f"Pergunta {question.code} tem destino incompatível com o escopo "
                    f"{self.scope} da seção {self.code}."
                )
        return self


class OnboardingTemplateDefinition(BaseModel):
    code: str = Field(min_length=1, max_length=100)
    version: int = Field(ge=1)
    title: str = Field(min_length=1, max_length=255)
    description: str | None = None
    sections: list[OnboardingSectionDefinition] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_unique_codes(self):
        section_codes = [section.code for section in self.sections]
        if len(section_codes) != len(set(section_codes)):
            raise ValueError("Template possui seções duplicadas.")
        question_codes = [
            question.code
            for section in self.sections
            for question in section.questions
        ]
        if len(question_codes) != len(set(question_codes)):
            raise ValueError("Template possui perguntas duplicadas entre seções.")
        if self.version >= 2:
            missing = [
                question.code
                for section in self.sections
                for question in section.questions
                if question.target is None
            ]
            if missing:
                raise ValueError(f"Perguntas sem destino (target): {', '.join(missing)}.")
        return self


class OnboardingTemplateNotFoundError(Exception):
    pass


TEMPLATES_DIR = Path(__file__).resolve().parent / "onboarding_templates"


@lru_cache(maxsize=8)
def get_onboarding_template(
    code: str = "default_business_v1",
) -> OnboardingTemplateDefinition:
    path = TEMPLATES_DIR / f"{code}.json"
    if not path.exists():
        raise OnboardingTemplateNotFoundError(code)
    with path.open(encoding="utf-8") as file:
        payload = json.load(file)
    return OnboardingTemplateDefinition.model_validate(payload)


@lru_cache(maxsize=1)
def list_onboarding_templates() -> tuple[OnboardingTemplateDefinition, ...]:
    templates: list[OnboardingTemplateDefinition] = []
    for path in sorted(TEMPLATES_DIR.glob("*.json")):
        with path.open(encoding="utf-8") as file:
            templates.append(OnboardingTemplateDefinition.model_validate(json.load(file)))
    return tuple(templates)
