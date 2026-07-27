"""channel scoped zernio profiles

Revision ID: a6b1c2d3e4f5
Revises: f04a8c2e71b3
Create Date: 2026-07-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a6b1c2d3e4f5"
down_revision: str | None = "f04a8c2e71b3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "channels",
        sa.Column("zernio_profile_id", sa.String(length=255), nullable=True),
    )

    # Preserva o Profile legado no Channel mais relevante de cada Company.
    # Outros Channels recebem Profiles próprios quando iniciarem a conexão.
    op.execute(
        """
        WITH ranked_channels AS (
            SELECT
                channels.id,
                channels.company_id,
                ROW_NUMBER() OVER (
                    PARTITION BY channels.company_id
                    ORDER BY
                        (channels.external_account_id IS NOT NULL) DESC,
                        (channels.connection_status = 'pending') DESC,
                        channels.created_at ASC
                ) AS position
            FROM channels
            JOIN companies ON companies.id = channels.company_id
            WHERE companies.zernio_profile_id IS NOT NULL
        )
        UPDATE channels
        SET zernio_profile_id = companies.zernio_profile_id
        FROM companies, ranked_channels
        WHERE channels.id = ranked_channels.id
          AND channels.company_id = companies.id
          AND ranked_channels.position = 1
        """
    )

    op.drop_index("uq_channels_pending_connection", table_name="channels")
    op.create_index(
        "uq_channels_zernio_profile_platform",
        "channels",
        ["zernio_profile_id", "type"],
        unique=True,
        postgresql_where=sa.text("zernio_profile_id IS NOT NULL"),
    )
    op.drop_constraint("uq_companies_zernio_profile_id", "companies", type_="unique")
    op.drop_column("companies", "zernio_profile_id")


def downgrade() -> None:
    op.add_column(
        "companies",
        sa.Column("zernio_profile_id", sa.String(length=255), nullable=True),
    )
    op.execute(
        """
        UPDATE companies
        SET zernio_profile_id = selected.zernio_profile_id
        FROM (
            SELECT DISTINCT ON (company_id)
                company_id,
                zernio_profile_id
            FROM channels
            WHERE zernio_profile_id IS NOT NULL
            ORDER BY company_id, created_at ASC
        ) AS selected
        WHERE companies.id = selected.company_id
        """
    )
    op.create_unique_constraint(
        "uq_companies_zernio_profile_id", "companies", ["zernio_profile_id"]
    )
    op.drop_index("uq_channels_zernio_profile_platform", table_name="channels")
    op.create_index(
        "uq_channels_pending_connection",
        "channels",
        ["company_id", "type"],
        unique=True,
        postgresql_where=sa.text("connection_status = 'pending'"),
    )
    op.drop_column("channels", "zernio_profile_id")
