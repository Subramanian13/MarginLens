from alembic import context

from app.config import Settings
from app.database import Base, Database
from app.financial import models  # Registers financial tables with Base.metadata.
from app.observability import models as trace_models  # Registers the trace table.


def run_migrations() -> None:
    settings = Settings()
    if context.is_offline_mode():
        context.configure(
            url=settings.database_url, target_metadata=Base.metadata, literal_binds=True
        )
        with context.begin_transaction():
            context.run_migrations()
        return

    database = Database(settings)
    try:
        with database.engine.connect() as connection:
            context.configure(connection=connection, target_metadata=Base.metadata)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        database.engine.dispose()


run_migrations()
