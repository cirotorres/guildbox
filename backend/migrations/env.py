"""Ambiente de execução das migrations Alembic.

A URL do banco vem das Settings (não do alembic.ini), evitando duplicar
credenciais. O metadata é o Base compartilhado; à medida que os modelos de
cada módulo forem criados, basta importá-los aqui para o autogenerate vê-los.
"""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.core.config import get_settings
from app.shared.models.base import Base

config = context.config
config.set_main_option("sqlalchemy.url", get_settings().database_url)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Ao adicionar modelos, importe-os para que o autogenerate os detecte.
from app.agents import models as agents_models  # noqa: F401,E402
from app.ai import models as ai_models  # noqa: F401,E402
from app.auth import models as auth_models  # noqa: F401,E402
from app.channels import models as channels_models  # noqa: F401,E402
from app.companies import models  # noqa: F401,E402
from app.conversations import models as conversations_models  # noqa: F401,E402
from app.documents import models as documents_models  # noqa: F401,E402
from app.knowledge import models as knowledge_models  # noqa: F401,E402
from app.scheduling import models as scheduling_models  # noqa: F401,E402

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
