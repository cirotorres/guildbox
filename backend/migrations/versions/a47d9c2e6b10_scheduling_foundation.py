"""scheduling foundation

Revision ID: a47d9c2e6b10
Revises: b8c2d3e4f5a6
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "a47d9c2e6b10"
down_revision: str | None = "b8c2d3e4f5a6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Necessário para igualdade de UUID dentro da exclusion constraint GiST.
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")

    op.create_table(
        "scheduling_professionals",
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column(
            "timezone",
            sa.String(length=64),
            nullable=False,
            server_default="America/Fortaleza",
        ),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("external_reference", sa.String(length=255), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("company_id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_scheduling_professionals_company_id",
        "scheduling_professionals",
        ["company_id"],
    )
    op.create_index(
        "ix_scheduling_professionals_company_active",
        "scheduling_professionals",
        ["company_id", "active"],
    )
    op.create_index(
        "uq_scheduling_professional_name_company_ci",
        "scheduling_professionals",
        ["company_id", sa.text("lower(name)")],
        unique=True,
    )

    op.create_table(
        "scheduling_professional_services",
        sa.Column("professional_id", sa.UUID(), nullable=False),
        sa.Column("service_id", sa.UUID(), nullable=False),
        sa.Column("duration_override_minutes", sa.Integer(), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("company_id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "duration_override_minutes IS NULL OR duration_override_minutes > 0",
            name="ck_scheduling_professional_service_duration",
        ),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["professional_id"],
            ["scheduling_professionals.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["service_id"], ["service_details.knowledge_id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "professional_id",
            "service_id",
            name="uq_scheduling_professional_service",
        ),
    )
    op.create_index(
        "ix_scheduling_professional_services_company_id",
        "scheduling_professional_services",
        ["company_id"],
    )
    op.create_index(
        "ix_scheduling_professional_services_professional_id",
        "scheduling_professional_services",
        ["professional_id"],
    )
    op.create_index(
        "ix_scheduling_professional_services_service_id",
        "scheduling_professional_services",
        ["service_id"],
    )
    op.create_index(
        "ix_scheduling_professional_services_company_service",
        "scheduling_professional_services",
        ["company_id", "service_id"],
    )

    op.create_table(
        "scheduling_availability_rules",
        sa.Column("professional_id", sa.UUID(), nullable=False),
        sa.Column("weekday", sa.Integer(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=True),
        sa.Column("effective_until", sa.Date(), nullable=True),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("company_id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "start_time < end_time", name="ck_scheduling_rule_time_order"
        ),
        sa.CheckConstraint(
            "weekday BETWEEN 0 AND 6", name="ck_scheduling_rule_weekday"
        ),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["professional_id"],
            ["scheduling_professionals.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "professional_id",
            "weekday",
            "start_time",
            "end_time",
            name="uq_scheduling_availability_rule",
        ),
    )
    op.create_index(
        "ix_scheduling_availability_rules_company_id",
        "scheduling_availability_rules",
        ["company_id"],
    )
    op.create_index(
        "ix_scheduling_availability_rules_professional_id",
        "scheduling_availability_rules",
        ["professional_id"],
    )
    op.create_index(
        "ix_scheduling_rules_professional_weekday",
        "scheduling_availability_rules",
        ["professional_id", "weekday"],
    )

    op.create_table(
        "scheduling_availability_blocks",
        sa.Column("professional_id", sa.UUID(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("company_id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "starts_at < ends_at", name="ck_scheduling_block_time_order"
        ),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["professional_id"],
            ["scheduling_professionals.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_scheduling_availability_blocks_company_id",
        "scheduling_availability_blocks",
        ["company_id"],
    )
    op.create_index(
        "ix_scheduling_availability_blocks_professional_id",
        "scheduling_availability_blocks",
        ["professional_id"],
    )
    op.create_index(
        "ix_scheduling_blocks_professional_period",
        "scheduling_availability_blocks",
        ["professional_id", "starts_at", "ends_at"],
    )

    op.create_table(
        "appointments",
        sa.Column("professional_id", sa.UUID(), nullable=False),
        sa.Column("customer_id", sa.UUID(), nullable=True),
        sa.Column("conversation_id", sa.UUID(), nullable=True),
        sa.Column("created_by_user_id", sa.UUID(), nullable=True),
        sa.Column("created_by_agent_id", sa.UUID(), nullable=True),
        sa.Column("confirmation_message_id", sa.UUID(), nullable=True),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column(
            "status",
            sa.String(length=24),
            server_default="confirmed",
            nullable=False,
        ),
        sa.Column("source", sa.String(length=16), nullable=False),
        sa.Column("customer_name_snapshot", sa.String(length=255), nullable=False),
        sa.Column("customer_contact_snapshot", sa.String(length=255), nullable=True),
        sa.Column("professional_name_snapshot", sa.String(length=255), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("idempotency_key", sa.UUID(), nullable=True),
        sa.Column(
            "confirmed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("company_id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "starts_at < ends_at", name="ck_appointments_time_order"
        ),
        postgresql.ExcludeConstraint(
            ("professional_id", "="),
            (
                sa.text("tstzrange(starts_at, ends_at, '[)'::text)"),
                "&&",
            ),
            where=sa.text("status = 'confirmed'::text"),
            using="gist",
            name="ex_appointments_professional_overlap",
        ),
        sa.ForeignKeyConstraint(
            ["confirmation_message_id"], ["messages.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["conversation_id"], ["conversations.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["created_by_agent_id"], ["agents.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"], ["users.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["customer_id"], ["customers.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["professional_id"],
            ["scheduling_professionals.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_appointments_company_id", "appointments", ["company_id"])
    op.create_index(
        "ix_appointments_company_start",
        "appointments",
        ["company_id", "starts_at"],
    )
    op.create_index("ix_appointments_conversation_id", "appointments", ["conversation_id"])
    op.create_index("ix_appointments_customer_id", "appointments", ["customer_id"])
    op.create_index(
        "ix_appointments_customer", "appointments", ["customer_id", "starts_at"]
    )
    op.create_index(
        "ix_appointments_professional_id", "appointments", ["professional_id"]
    )
    op.create_index(
        "uq_appointments_company_idempotency",
        "appointments",
        ["company_id", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )

    op.create_table(
        "appointment_items",
        sa.Column("appointment_id", sa.UUID(), nullable=False),
        sa.Column("service_id", sa.UUID(), nullable=True),
        sa.Column("service_name_snapshot", sa.String(length=255), nullable=False),
        sa.Column("quantity", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("duration_minutes", sa.Integer(), nullable=False),
        sa.Column("unit_price", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("position", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("company_id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "duration_minutes > 0", name="ck_appointment_items_duration"
        ),
        sa.CheckConstraint(
            "unit_price IS NULL OR unit_price >= 0",
            name="ck_appointment_items_price",
        ),
        sa.CheckConstraint("quantity > 0", name="ck_appointment_items_quantity"),
        sa.ForeignKeyConstraint(
            ["appointment_id"], ["appointments.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["service_id"], ["service_details.knowledge_id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "appointment_id", "position", name="uq_appointment_items_position"
        ),
    )
    op.create_index(
        "ix_appointment_items_appointment_id",
        "appointment_items",
        ["appointment_id"],
    )
    op.create_index(
        "ix_appointment_items_company_id", "appointment_items", ["company_id"]
    )

    op.create_table(
        "appointment_drafts",
        sa.Column("conversation_id", sa.UUID(), nullable=False),
        sa.Column("customer_id", sa.UUID(), nullable=False),
        sa.Column("agent_id", sa.UUID(), nullable=True),
        sa.Column(
            "status",
            sa.String(length=32),
            server_default="collecting",
            nullable=False,
        ),
        sa.Column(
            "collected_data",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("last_message_id", sa.UUID(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_appointment_id", sa.UUID(), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("company_id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["agent_id"], ["agents.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["company_id"], ["companies.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["completed_appointment_id"], ["appointments.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"], ["conversations.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["customer_id"], ["customers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["last_message_id"], ["messages.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_appointment_drafts_company_id", "appointment_drafts", ["company_id"]
    )
    op.create_index(
        "ix_appointment_drafts_company_status",
        "appointment_drafts",
        ["company_id", "status"],
    )
    op.create_index(
        "ix_appointment_drafts_conversation_id",
        "appointment_drafts",
        ["conversation_id"],
    )
    op.create_index(
        "uq_appointment_drafts_active_conversation",
        "appointment_drafts",
        ["conversation_id"],
        unique=True,
        postgresql_where=sa.text(
            "status IN ('collecting', 'awaiting_slot', 'awaiting_confirmation')"
        ),
    )


def downgrade() -> None:
    op.drop_table("appointment_drafts")
    op.drop_table("appointment_items")
    op.drop_table("appointments")
    op.drop_table("scheduling_availability_blocks")
    op.drop_table("scheduling_availability_rules")
    op.drop_table("scheduling_professional_services")
    op.drop_table("scheduling_professionals")
