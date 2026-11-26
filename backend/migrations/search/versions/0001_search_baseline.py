"""Existing pgvector search projection baseline."""

from pathlib import Path
from alembic import op

revision = "0001_search_baseline"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    source = Path(__file__).parents[1] / "schema.sql"
    # psycopg extended queries accept multiple statements without bound parameters.
    op.get_bind().exec_driver_sql(
        source.read_text(), execution_options={"no_parameters": True}
    )


def downgrade():
    raise RuntimeError(
        "Search baseline downgrade would destroy indexed data; restore a reviewed backup."
    )
