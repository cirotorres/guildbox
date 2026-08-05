"""Templates editáveis do onboarding de conhecimento.

Para alterar perguntas/categorias do onboarding, edite os arquivos JSON em:

`backend/app/knowledge/onboarding_templates/*.json`

Cada pergunta precisa manter um `code` estável, pois ele é usado para mapear
respostas, preview e publicações.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, Field, model_validator


class OnboardingQuestionOption(BaseModel):
    value: str
    label: str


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
    destinations: list[str] = Field(default_factory=list)


class OnboardingSectionDefinition(BaseModel):
    code: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=255)
    description: str | None = None
    questions: list[OnboardingQuestionDefinition] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_unique_questions(self):
        codes = [question.code for question in self.questions]
        if len(codes) != len(set(codes)):
            raise ValueError(f"Seção {self.code} possui perguntas duplicadas.")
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
