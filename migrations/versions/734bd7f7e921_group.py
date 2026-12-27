"""Expiring, revocable group cart invites."""

from alembic import op
import sqlalchemy as sa

revision = "734bd7f7e921"
down_revision = "29db64133c60"
branch_labels = depends_on = None


def upgrade():
    op.add_column("carts", sa.Column("invite_digest", sa.String(64)))
    op.add_column("carts", sa.Column("invite_until", sa.Integer()))
    op.create_index("ix_cart_invite", "carts", ["invite_digest"], unique=True)


def downgrade():
    op.drop_index("ix_cart_invite", table_name="carts")
    op.drop_column("carts", "invite_until")
    op.drop_column("carts", "invite_digest")
