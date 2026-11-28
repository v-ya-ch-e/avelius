from alembic import context
from app.db import SCHEMA, engine

with engine.connect() as connection:
    context.configure(connection=connection, version_table_schema=SCHEMA)
    with context.begin_transaction():
        context.run_migrations()
