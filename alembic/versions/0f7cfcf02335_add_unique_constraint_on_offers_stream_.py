"""add unique constraint on offers (stream_id, offer_id)

Revision ID: 0f7cfcf02335
Revises: 31dc925b3746
Create Date: 2026-07-09 22:27:30.415466

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = '0f7cfcf02335'
down_revision: Union[str, Sequence[str], None] = '31dc925b3746'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_unique_constraint('uq_offers_stream_id_offer_id', 'offers', ['stream_id', 'offer_id'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('uq_offers_stream_id_offer_id', 'offers', type_='unique')
