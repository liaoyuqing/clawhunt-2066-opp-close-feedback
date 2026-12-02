"""Create the opportunity close schema.

Revision ID: 0001_opp_close
Revises:
Create Date: 2026-12-02

Creates the company, opportunity, demand_item, deal_record,
company_timeline_entry, company_relation and company_performance_stat tables
with the shared audit columns of the platform convention.
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001_opp_close"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create every table of the opportunity close flow."""
    op.create_table(
        "company",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("site_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "opportunity",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("site_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="open"),
        sa.Column("stage", sa.String(length=32), nullable=False, server_default="matching"),
        sa.Column("requester_company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("candidate_company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("on_hold_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["requester_company_id"], ["company.id"]),
        sa.ForeignKeyConstraint(["candidate_company_id"], ["company.id"]),
    )
    op.create_table(
        "demand_item",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("site_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("opportunity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="matching"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunity.id"]),
    )
    op.create_table(
        "deal_record",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("site_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("opportunity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("deal_cents", sa.Integer(), nullable=True),
        sa.Column("feedback_a", sa.Integer(), nullable=True),
        sa.Column("feedback_b", sa.Integer(), nullable=True),
        sa.Column("outcome", sa.String(length=16), nullable=False),
        sa.Column("lost_reason", sa.String(length=32), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunity.id"]),
    )
    op.create_table(
        "company_timeline_entry",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("site_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("ref_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("outcome", sa.String(length=16), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["company_id"], ["company.id"]),
    )
    op.create_table(
        "company_relation",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("site_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("company_a", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("company_b", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("relation_type", sa.String(length=32), nullable=False, server_default="cooperated"),
        sa.Column("source", sa.String(length=32), nullable=False, server_default="deal_record"),
        sa.Column("deal_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("outcome", sa.String(length=16), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["company_a"], ["company.id"]),
        sa.ForeignKeyConstraint(["company_b"], ["company.id"]),
        sa.UniqueConstraint("org_id", "site_id", "deal_id", name="uq_company_relation_deal_id"),
    )
    op.create_table(
        "company_performance_stat",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("site_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("closed_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("successful_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["company_id"], ["company.id"]),
        sa.UniqueConstraint("org_id", "site_id", "company_id", name="uq_company_performance_stat_company"),
    )
    op.create_index("ix_opportunity_status", "opportunity", ["status"])
    op.create_index("ix_demand_item_opportunity_id", "demand_item", ["opportunity_id"])
    op.create_index("ix_deal_record_opportunity_id", "deal_record", ["opportunity_id"])
    op.create_index("ix_timeline_entry_company_id", "company_timeline_entry", ["company_id"])
    op.create_index("ix_timeline_entry_ref_id", "company_timeline_entry", ["ref_id"])
    op.create_index("ix_company_relation_deal_id", "company_relation", ["deal_id"])


def downgrade() -> None:
    """Drop every table of the opportunity close flow."""
    op.drop_index("ix_company_relation_deal_id", table_name="company_relation")
    op.drop_index("ix_timeline_entry_ref_id", table_name="company_timeline_entry")
    op.drop_index("ix_timeline_entry_company_id", table_name="company_timeline_entry")
    op.drop_index("ix_deal_record_opportunity_id", table_name="deal_record")
    op.drop_index("ix_demand_item_opportunity_id", table_name="demand_item")
    op.drop_index("ix_opportunity_status", table_name="opportunity")
    op.drop_table("company_performance_stat")
    op.drop_table("company_relation")
    op.drop_table("company_timeline_entry")
    op.drop_table("deal_record")
    op.drop_table("demand_item")
    op.drop_table("opportunity")
    op.drop_table("company")
