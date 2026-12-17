"""Initial schema: users, auth_sessions, analysis_records, leads

Revision ID: 0001
Revises:
Create Date: 2024-01-01 00:00:00.000000

Creates all four application tables from scratch.  When upgrading an existing
database that was bootstrapped via create_all() (i.e. no prior migrations),
run with --run-syncdb or apply the stamp command first:

    alembic stamp 0001

"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

# ---------------------------------------------------------------------------
revision: str = "0001"
down_revision: str | None = None
branch_labels = None
depends_on = None
# ---------------------------------------------------------------------------


def upgrade() -> None:
    # ── users ────────────────────────────────────────────────────────────────
    op.create_table(
        "users",
        sa.Column("user_id", sa.String(36), nullable=False),
        sa.Column("full_name", sa.String(150), nullable=False),
        sa.Column("institution_name", sa.String(300), nullable=False),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("password_hash", sa.Text, nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("user_id", name="pk_users"),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    # ── auth_sessions ─────────────────────────────────────────────────────────
    op.create_table(
        "auth_sessions",
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("user_id", sa.String(36), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("token_hash", name="pk_auth_sessions"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.user_id"],
            name="fk_auth_sessions_user_id",
            ondelete="CASCADE",
        ),
    )
    op.create_index("ix_auth_sessions_user_id", "auth_sessions", ["user_id"])

    # ── analysis_records ──────────────────────────────────────────────────────
    op.create_table(
        "analysis_records",
        sa.Column("analysis_id", sa.String(36), nullable=False),
        sa.Column("institution_name", sa.String(300), nullable=False),
        sa.Column("filename", sa.Text, nullable=False),
        sa.Column("overall_score", sa.Integer, nullable=False),
        sa.Column("readiness_level", sa.String(100), nullable=False),
        sa.Column("result", sa.JSON, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("analysis_id", name="pk_analysis_records"),
    )
    op.create_index(
        "ix_analysis_records_institution_name",
        "analysis_records",
        ["institution_name"],
    )

    # ── leads ─────────────────────────────────────────────────────────────────
    op.create_table(
        "leads",
        sa.Column("id", sa.Integer, nullable=False, autoincrement=True),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("official_email", sa.String(320), nullable=False),
        sa.Column("institution", sa.String(300), nullable=False),
        sa.Column("designation", sa.String(200), nullable=False),
        sa.Column("consent", sa.Boolean, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_leads"),
    )
    op.create_index("ix_leads_official_email", "leads", ["official_email"])


def downgrade() -> None:
    op.drop_index("ix_leads_official_email", table_name="leads")
    op.drop_table("leads")

    op.drop_index(
        "ix_analysis_records_institution_name", table_name="analysis_records"
    )
    op.drop_table("analysis_records")

    op.drop_index("ix_auth_sessions_user_id", table_name="auth_sessions")
    op.drop_table("auth_sessions")

    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")
