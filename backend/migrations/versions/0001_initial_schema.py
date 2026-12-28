"""Create the initial store schema.

Revision ID: 0001_initial_schema
Revises:
"""
from alembic import op

from app.models.models import db


revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    db.metadata.create_all(bind=op.get_bind())


def downgrade():
    raise RuntimeError("Restore a database backup instead of downgrading the initial schema.")
