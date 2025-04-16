"""initial schema

Revision ID: initial_schema
Revises: 
Create Date: 2024-04-16 15:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'initial_schema'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create users table
    op.create_table('users',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('username', sa.String(), nullable=True),
        sa.Column('first_name', sa.String(), nullable=True),
        sa.Column('last_name', sa.String(), nullable=True),
        sa.Column('bio', sa.String(), nullable=True),
        sa.Column('interests', sa.String(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id')
    )

    # Create active_users table
    op.create_table('active_users',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('search_type', sa.String(), nullable=True),
        sa.Column('message_id', sa.BigInteger(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.user_id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id')
    )

    # Create active_matches table
    op.create_table('active_matches',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user1_id', sa.BigInteger(), nullable=False),
        sa.Column('user2_id', sa.BigInteger(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('user1_message_id', sa.BigInteger(), nullable=True),
        sa.Column('user2_message_id', sa.BigInteger(), nullable=True),
        sa.ForeignKeyConstraint(['user1_id'], ['users.user_id'], ),
        sa.ForeignKeyConstraint(['user2_id'], ['users.user_id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user1_id'),
        sa.UniqueConstraint('user2_id')
    )

    # Create match_history table
    op.create_table('match_history',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user1_id', sa.BigInteger(), nullable=False),
        sa.Column('user2_id', sa.BigInteger(), nullable=False),
        sa.Column('matched_at', sa.DateTime(), nullable=True),
        sa.Column('ended_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['user1_id'], ['users.user_id'], ),
        sa.ForeignKeyConstraint(['user2_id'], ['users.user_id'], ),
        sa.PrimaryKeyConstraint('id')
    )

    # Create user_ratings table
    op.create_table('user_ratings',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('rated_by_id', sa.BigInteger(), nullable=False),
        sa.Column('rating', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['rated_by_id'], ['users.user_id'], ),
        sa.ForeignKeyConstraint(['user_id'], ['users.user_id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'rated_by_id', name='uix_user_rated_by')
    )


def downgrade() -> None:
    op.drop_table('user_ratings')
    op.drop_table('match_history')
    op.drop_table('active_matches')
    op.drop_table('active_users')
    op.drop_table('users') 