"""what made a picture or a clip (ADR-0111, stage MW1)

`made_with` on `images` and `videos` is the JSON record of the model, where it ran (this computer
or a cloud provider), what a cloud run cost and how long the job took, written when the job
finishes. Null on rows from before this. The desktop profile's SQLite file gets the same column
through its own numbered migration.

Revision ID: 0028
Revises: 0027
"""

import sqlalchemy as sa
from alembic import op

revision = "0028"
down_revision = "0027"


def upgrade() -> None:
    for table in ("images", "videos"):
        op.add_column(table, sa.Column("made_with", sa.Text))


def downgrade() -> None:
    for table in ("videos", "images"):
        op.drop_column(table, "made_with")
