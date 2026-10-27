"""company rules to profile, policies and agent (data)

Spec 0003, migration B: migração de dados e remoção de `company_rules`.
Depende do schema criado pela migration A (`b141b129d766`).

Passos, na ordem da SPEC §7:

2. marca como Base principal a Base ativa mais antiga de cada Company sem
   principal;
3. regras de onboarding `agent.tone`/`agent.boundaries` ainda ativas: se a
   Base tem exatamente um Agent, o conteúdo vai para os campos de
   comportamento desse Agent; "Não ofereça:" vai para `not_served` do Perfil
   em qualquer caso (é fato da Company). A regra é arquivada e a publicação é
   regravada como `agent_behavior`/`archived` sem `target_id`;
4. toda linha restante de `company_rule` vira política (`category=other`). As
   regras arquivadas no passo 3 também viram políticas, **arquivadas**, para
   não perder o texto nem deixar `knowledge.kind` órfão;
5. FAQs sintéticas do onboarding (identidade, endereço, horário, pagamento,
   acesso) preenchem o Perfil a partir do run publicado mais recente e são
   arquivadas;
6. o índice estruturado das Bases afetadas é apagado e marcado `pending`;
7. `DROP TABLE company_rules`.

Os valores copiados respeitam os limites da API (Perfil e Agent), para que um
PUT/PATCH posterior do mesmo conteúdo continue válido. Lógica autocontida: não
importa código da aplicação, que pode mudar depois desta revisão.

`downgrade()` recria `company_rules` vazia e remove políticas e publicações
sem equivalente no schema antigo. Perda de dados no downgrade é aceita (SPEC
§7): Perfil e comportamento do Agent não voltam a ser regras.

Revision ID: 68a3dc740060
Revises: b141b129d766
Create Date: 2026-10-27 00:00:00.000000
"""

import json
import re
from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op

revision: str = "68a3dc740060"
down_revision: str | None = "b141b129d766"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

LEGACY_LABELS = (
    "Tom",
    "Uso de emojis",
    "Identificação",
    "Chame humano quando",
    "Não ofereça",
    "Não responda sobre",
    "Nunca prometa",
)
_LABEL_PATTERN = re.compile(
    r"(?:^|(?<=\s))(" + "|".join(re.escape(label) for label in LEGACY_LABELS) + r"):\s*"
)
SYNTHETIC_FAQ_SOURCES = (
    "business.identity",
    "business.address",
    "business.service_hours",
    "business.payment_methods",
    "business.parking_or_access",
)
# Campo do Perfil → limite de texto (None = lista) e limite de itens da API.
PROFILE_TEXT_LIMITS = {
    "public_name": 120,
    "segment": 120,
    "short_description": 800,
    "address": 600,
    "reference_point": 200,
    "service_hours": 600,
    "holidays": 600,
    "parking_or_access": 800,
}
PROFILE_LIST_LIMITS = {
    "main_offers": 20,
    "differentiators": 20,
    "not_served": 30,
    "payment_methods": 20,
    "official_contacts": 20,
}
LIST_ITEM_LIMIT = 300


def parse_legacy_rule(instruction: str) -> dict[str, str]:
    """Separa `Rótulo: valor.` das regras geradas pelo onboarding v1."""
    matches = list(_LABEL_PATTERN.finditer(instruction))
    parsed: dict[str, str] = {}
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(instruction)
        value = instruction[match.end() : end].strip()
        if value.endswith("."):
            value = value[:-1].rstrip()
        if value:
            parsed[match.group(1)] = value
    return parsed


def split_items(value: str | None, *, limit: int = 30) -> list[str]:
    if not value:
        return []
    items = [item.strip().rstrip(".").strip() for item in value.split(";")]
    return [item[:LIST_ITEM_LIMIT] for item in items if item][:limit]


def emoji_usage(value: str | None) -> str | None:
    if not value:
        return None
    lowered = value.casefold()
    if "não usar" in lowered or "nao usar" in lowered:
        return "none"
    if "pouc" in lowered:
        return "few"
    if "moderad" in lowered:
        return "moderate"
    return None


def _answer_text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, list):
        value = "\n".join(str(item) for item in value)
    text = str(value).strip()
    return text or None


def _answer_items(value: Any) -> list[str]:
    if value is None:
        return []
    raw = value if isinstance(value, list) else str(value).splitlines()
    return [str(item).strip()[:LIST_ITEM_LIMIT] for item in raw if str(item).strip()]


def upgrade() -> None:
    bind = op.get_bind()
    _mark_primary_bases(bind)
    affected_bases: set[str] = set()
    _move_behavior_rules(bind, affected_bases)
    _convert_remaining_rules(bind, affected_bases)
    _profile_from_synthetic_faqs(bind, affected_bases)
    _reset_structured_index(bind, affected_bases)
    op.drop_table("company_rules")


def downgrade() -> None:
    op.create_table(
        "company_rules",
        sa.Column("knowledge_id", sa.UUID(), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("instruction", sa.Text(), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["knowledge_id"], ["knowledge.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("knowledge_id"),
    )
    op.execute(
        "DELETE FROM knowledge_onboarding_publications "
        "WHERE target_kind IN ('policy', 'agent_behavior')"
    )
    op.execute("DELETE FROM knowledge WHERE kind = 'policy'")


def _mark_primary_bases(bind) -> None:
    bind.execute(
        sa.text(
            """
            UPDATE knowledge_bases AS kb SET is_primary = true
            FROM (
                SELECT DISTINCT ON (company_id) id, company_id
                FROM knowledge_bases
                WHERE status = 'active'
                ORDER BY company_id, created_at, id
            ) AS oldest
            WHERE kb.id = oldest.id
              AND NOT EXISTS (
                  SELECT 1 FROM knowledge_bases AS p
                  WHERE p.company_id = oldest.company_id AND p.is_primary
              )
            """
        )
    )


def _primary_base_id(bind, company_id) -> str | None:
    return bind.execute(
        sa.text(
            "SELECT id FROM knowledge_bases WHERE company_id = :company AND is_primary"
        ),
        {"company": company_id},
    ).scalar()


def _move_behavior_rules(bind, affected_bases: set[str]) -> None:
    rows = bind.execute(
        sa.text(
            """
            SELECT DISTINCT k.id, k.company_id, k.knowledge_base_id, p.source_code,
                   r.instruction, kb.created_at AS base_created_at
            FROM knowledge_onboarding_publications AS p
            JOIN knowledge AS k ON k.id = p.target_id
            JOIN company_rules AS r ON r.knowledge_id = k.id
            JOIN knowledge_bases AS kb ON kb.id = k.knowledge_base_id
            WHERE p.target_kind = 'company_rule'
              AND p.source_code IN ('agent.tone', 'agent.boundaries')
              AND k.kind = 'company_rule'
              AND k.status = 'active'
            ORDER BY k.company_id, kb.created_at, k.knowledge_base_id, p.source_code
            """
        )
    ).mappings().all()
    for row in rows:
        parsed = parse_legacy_rule(row["instruction"])
        agents = bind.execute(
            sa.text(
                "SELECT agent_id FROM agent_knowledge_bases "
                "WHERE knowledge_base_id = :base AND company_id = :company"
            ),
            {"base": row["knowledge_base_id"], "company": row["company_id"]},
        ).scalars().all()
        if len(agents) == 1:
            _copy_to_agent(bind, agents[0], row["source_code"], row["instruction"], parsed)
        not_served = split_items(parsed.get("Não ofereça"))
        if not_served and _merge_profile(bind, row["company_id"], {"not_served": not_served}):
            if primary := _primary_base_id(bind, row["company_id"]):
                affected_bases.add(str(primary))
        bind.execute(
            sa.text("UPDATE knowledge SET status = 'archived', updated_at = now() WHERE id = :id"),
            {"id": row["id"]},
        )
        bind.execute(
            sa.text(
                "UPDATE knowledge_onboarding_publications "
                "SET target_kind = 'agent_behavior', action = 'archived', target_id = NULL, "
                "updated_at = now() "
                "WHERE target_id = :id AND target_kind = 'company_rule'"
            ),
            {"id": row["id"]},
        )
        affected_bases.add(str(row["knowledge_base_id"]))


def _copy_to_agent(bind, agent_id, source_code: str, instruction: str, parsed: dict) -> None:
    values: dict[str, Any] = {}
    if source_code == "agent.tone":
        tone = parsed.get("Tom") or instruction.strip()
        values["communication_tone"] = tone[:255]
        if usage := emoji_usage(parsed.get("Uso de emojis")):
            values["emoji_usage"] = usage
        if disclosure := parsed.get("Identificação"):
            values["disclosure"] = disclosure[:600]
    else:
        for label, field in (
            ("Chame humano quando", "handoff_rules"),
            ("Não responda sobre", "forbidden_topics"),
            ("Nunca prometa", "never_promise"),
        ):
            if items := split_items(parsed.get(label)):
                values[field] = json.dumps(items, ensure_ascii=False)
    if not values:
        return
    assignments = ", ".join(
        f"{field} = CAST(:{field} AS jsonb)"
        if field in {"handoff_rules", "forbidden_topics", "never_promise"}
        else f"{field} = :{field}"
        for field in values
    )
    bind.execute(
        sa.text(
            f"UPDATE agents SET {assignments}, config_version = config_version + 1, "
            "updated_at = now() WHERE id = :agent_id"
        ),
        {**values, "agent_id": agent_id},
    )


def _convert_remaining_rules(bind, affected_bases: set[str]) -> None:
    bases = bind.execute(
        sa.text("SELECT DISTINCT knowledge_base_id FROM knowledge WHERE kind = 'company_rule'")
    ).scalars().all()
    affected_bases.update(str(base) for base in bases)
    bind.execute(
        sa.text(
            """
            INSERT INTO customer_policies (knowledge_id, title, content, category, priority)
            SELECT r.knowledge_id, r.title, r.instruction, 'other', r.priority
            FROM company_rules AS r
            JOIN knowledge AS k ON k.id = r.knowledge_id
            WHERE k.kind = 'company_rule'
            """
        )
    )
    # Linha de `knowledge` sem regra correspondente não tem conteúdo a preservar.
    bind.execute(
        sa.text(
            "DELETE FROM knowledge AS k WHERE k.kind = 'company_rule' AND NOT EXISTS "
            "(SELECT 1 FROM company_rules AS r WHERE r.knowledge_id = k.id)"
        )
    )
    bind.execute(
        sa.text(
            "UPDATE knowledge SET kind = 'policy', updated_at = now() "
            "WHERE kind = 'company_rule'"
        )
    )
    bind.execute(
        sa.text(
            "UPDATE knowledge_onboarding_publications SET target_kind = CASE "
            "WHEN target_id IS NULL AND source_code LIKE 'agent.%' THEN 'agent_behavior' "
            "ELSE 'policy' END, updated_at = now() "
            "WHERE target_kind = 'company_rule'"
        )
    )


def _profile_from_synthetic_faqs(bind, affected_bases: set[str]) -> None:
    sources = sa.bindparam("sources", expanding=True)
    companies = bind.execute(
        sa.text(
            "SELECT DISTINCT company_id FROM knowledge_onboarding_publications "
            "WHERE target_kind = 'faq' AND source_code IN :sources"
        ).bindparams(sources),
        {"sources": list(SYNTHETIC_FAQ_SOURCES)},
    ).scalars().all()
    for company_id in companies:
        # O run publicado mais recente entre os que geraram as FAQs sintéticas:
        # é de onde vieram os fatos que elas repetiam.
        answers = bind.execute(
            sa.text(
                "SELECT r.answers FROM knowledge_onboarding_runs AS r "
                "WHERE r.company_id = :company AND r.status = 'published' "
                "AND r.id IN (SELECT run_id FROM knowledge_onboarding_publications "
                "WHERE company_id = :company AND target_kind = 'faq' "
                "AND source_code IN :sources) "
                "ORDER BY r.published_at DESC NULLS LAST, r.created_at DESC LIMIT 1"
            ).bindparams(sources),
            {"company": company_id, "sources": list(SYNTHETIC_FAQ_SOURCES)},
        ).scalar() or {}
        values: dict[str, Any] = {}
        for field in (*PROFILE_TEXT_LIMITS, *PROFILE_LIST_LIMITS):
            raw = answers.get(f"business.{field}")
            if field in PROFILE_LIST_LIMITS:
                items = _answer_items(raw)
                if items:
                    values[field] = items
            elif text := _answer_text(raw):
                values[field] = text
        if values and _merge_profile(bind, company_id, values):
            if primary := _primary_base_id(bind, company_id):
                affected_bases.add(str(primary))

        faq_rows = bind.execute(
            sa.text(
                "SELECT DISTINCT k.id, k.knowledge_base_id "
                "FROM knowledge_onboarding_publications AS p "
                "JOIN knowledge AS k ON k.id = p.target_id "
                "WHERE p.company_id = :company AND p.target_kind = 'faq' "
                "AND p.source_code IN :sources"
            ).bindparams(sources),
            {"company": company_id, "sources": list(SYNTHETIC_FAQ_SOURCES)},
        ).mappings().all()
        for faq in faq_rows:
            bind.execute(
                sa.text(
                    "UPDATE knowledge SET status = 'archived', updated_at = now() WHERE id = :id"
                ),
                {"id": faq["id"]},
            )
            affected_bases.add(str(faq["knowledge_base_id"]))
        bind.execute(
            sa.text(
                "UPDATE knowledge_onboarding_publications SET action = 'archived', "
                "updated_at = now() "
                "WHERE company_id = :company AND target_kind = 'faq' AND source_code IN :sources"
            ).bindparams(sources),
            {"company": company_id, "sources": list(SYNTHETIC_FAQ_SOURCES)},
        )


def _merge_profile(bind, company_id, values: dict[str, Any]) -> bool:
    """Preenche campos vazios e une listas; devolve True se algo mudou."""
    current = bind.execute(
        sa.text("SELECT * FROM company_profiles WHERE company_id = :company"),
        {"company": company_id},
    ).mappings().first()
    merged: dict[str, Any] = {}
    for field, value in values.items():
        existing = current[field] if current is not None else None
        if field in PROFILE_LIST_LIMITS:
            combined = list(existing or [])
            combined += [item for item in value if item not in combined]
            combined = combined[: PROFILE_LIST_LIMITS[field]]
            if combined != list(existing or []):
                merged[field] = combined
        elif not existing:
            merged[field] = value[: PROFILE_TEXT_LIMITS[field]]
    if not merged:
        return False
    params = {
        field: json.dumps(value, ensure_ascii=False) if field in PROFILE_LIST_LIMITS else value
        for field, value in merged.items()
    }
    placeholders = {
        field: f"CAST(:{field} AS jsonb)" if field in PROFILE_LIST_LIMITS else f":{field}"
        for field in merged
    }
    if current is None:
        columns = ", ".join(["company_id", *merged])
        values_sql = ", ".join([":company", *placeholders.values()])
        bind.execute(
            sa.text(f"INSERT INTO company_profiles ({columns}) VALUES ({values_sql})"),
            {**params, "company": company_id},
        )
    else:
        assignments = ", ".join(f"{field} = {placeholders[field]}" for field in merged)
        bind.execute(
            sa.text(
                f"UPDATE company_profiles SET {assignments}, "
                "content_version = content_version + 1, updated_at = now() "
                "WHERE company_id = :company"
            ),
            {**params, "company": company_id},
        )
    return True


def _reset_structured_index(bind, affected_bases: set[str]) -> None:
    legacy = bind.execute(
        sa.text(
            "SELECT DISTINCT knowledge_base_id FROM structured_knowledge_embeddings "
            "WHERE kind = 'company_rule'"
        )
    ).scalars().all()
    base_ids = sorted(affected_bases | {str(base) for base in legacy})
    if not base_ids:
        return
    ids = sa.bindparam("ids", expanding=True)
    bind.execute(
        sa.text(
            "DELETE FROM structured_knowledge_embeddings "
            "WHERE CAST(knowledge_base_id AS text) IN :ids"
        ).bindparams(ids),
        {"ids": base_ids},
    )
    bind.execute(
        sa.text(
            "UPDATE knowledge_bases SET structured_index_status = 'pending', updated_at = now() "
            "WHERE CAST(id AS text) IN :ids"
        ).bindparams(ids),
        {"ids": base_ids},
    )
