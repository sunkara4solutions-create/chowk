"""company shift staffing and QR attendance

Revision ID: a7b8c9d0e1f2
Revises: f1a2b3c4d5e6
Create Date: 2026-12-05
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = 'a7b8c9d0e1f2'
down_revision = 'f1a2b3c4d5e6'
branch_labels = None
depends_on = None


def _uuid(name, *args, **kw):
    return sa.Column(name, postgresql.UUID(as_uuid=True), *args, **kw)


def upgrade() -> None:
    skill_enum = postgresql.ENUM(name='skillenum', create_type=False)

    op.create_table(
        'companies',
        _uuid('company_id', primary_key=True),
        _uuid('owner_contractor_id', sa.ForeignKey('contractors.contractor_id'), nullable=False, unique=True),
        sa.Column('name', sa.String(200), nullable=False),
        sa.Column('created_at', sa.DateTime()),
    )
    op.create_table(
        'company_contractors',
        _uuid('id', primary_key=True),
        _uuid('company_id', sa.ForeignKey('companies.company_id'), nullable=False, index=True),
        _uuid('contractor_id', sa.ForeignKey('contractors.contractor_id'), nullable=False, index=True),
        sa.Column('created_at', sa.DateTime()),
        sa.UniqueConstraint('company_id', 'contractor_id', name='uq_company_contractor'),
    )
    op.create_table(
        'shift_demands',
        _uuid('demand_id', primary_key=True),
        _uuid('company_id', sa.ForeignKey('companies.company_id'), nullable=False, index=True),
        sa.Column('shift_date', sa.Date(), nullable=False, index=True),
        sa.Column('shift_name', sa.String(50), nullable=False),
        sa.Column('start_time', sa.Time(), nullable=False),
        sa.Column('end_time', sa.Time(), nullable=False),
        sa.Column('skill', skill_enum, nullable=False),
        sa.Column('required_count', sa.Integer(), nullable=False),
        sa.Column('rate', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('location', sa.String(300), nullable=False),
        sa.Column('notes', sa.Text()),
        sa.Column('status', sa.String(20), nullable=False, server_default='open'),
        sa.Column('created_at', sa.DateTime()),
    )
    op.create_table(
        'shift_allocations',
        _uuid('allocation_id', primary_key=True),
        _uuid('demand_id', sa.ForeignKey('shift_demands.demand_id'), nullable=False, index=True),
        _uuid('contractor_id', sa.ForeignKey('contractors.contractor_id'), nullable=False, index=True),
        _uuid('job_id', sa.ForeignKey('jobs.job_id'), nullable=False, unique=True),
        sa.Column('count', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime()),
        sa.UniqueConstraint('demand_id', 'contractor_id', name='uq_demand_contractor'),
    )
    op.create_table(
        'contractor_workers',
        _uuid('id', primary_key=True),
        _uuid('contractor_id', sa.ForeignKey('contractors.contractor_id'), nullable=False, index=True),
        _uuid('worker_id', sa.ForeignKey('workers.worker_id'), nullable=False, index=True),
        sa.Column('created_at', sa.DateTime()),
        sa.UniqueConstraint('contractor_id', 'worker_id', name='uq_contractor_worker'),
    )
    op.create_table(
        'attendance',
        _uuid('attendance_id', primary_key=True),
        _uuid('company_id', sa.ForeignKey('companies.company_id'), nullable=False, index=True),
        _uuid('worker_id', sa.ForeignKey('workers.worker_id'), nullable=False, index=True),
        _uuid('demand_id', sa.ForeignKey('shift_demands.demand_id'), index=True),
        _uuid('contractor_id', sa.ForeignKey('contractors.contractor_id')),
        sa.Column('shift_date', sa.Date(), nullable=False, index=True),
        sa.Column('check_in_at', sa.DateTime(), nullable=False),
        sa.Column('check_out_at', sa.DateTime()),
        sa.Column('created_at', sa.DateTime()),
    )


def downgrade() -> None:
    for table in ('attendance', 'contractor_workers', 'shift_allocations',
                  'shift_demands', 'company_contractors', 'companies'):
        op.drop_table(table)
