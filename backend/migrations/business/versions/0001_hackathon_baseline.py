"""Preserve the latest Hackathon EF schema and migration lineage."""

from pathlib import Path
from alembic import op

revision = "business_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
    sql = Path(__file__).parents[1].joinpath("baseline.sql").read_text()
    connection.exec_driver_sql(sql, execution_options={"no_parameters": True})


def downgrade():
    raise RuntimeError(
        "Baseline downgrade would destroy migrated data; restore a verified backup instead."
    )
