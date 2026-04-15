"""Initial schema

Revision ID: 001
Revises: 
Create Date: 2025-01-15 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic
revision: str = '001'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create enum types
    op.execute("CREATE TYPE abuse_category AS ENUM ('fraud_scam', 'harassment_bullying', 'hate_speech', 'spam_inauthentic', 'violence_threats', 'csam_child_safety', 'ip_violation', 'other')")
    op.execute("CREATE TYPE severity_level AS ENUM ('P0_critical', 'P1_high', 'P2_medium', 'P3_low', 'P4_informational')")
    op.execute("CREATE TYPE report_status AS ENUM ('submitted', 'triaging', 'triaged', 'human_review', 'action_taken', 'dismissed', 'appealed')")
    op.execute("CREATE TYPE recommended_action AS ENUM ('no_action', 'warn_user', 'restrict_feature', 'temp_suspend_24h', 'temp_suspend_7d', 'temp_suspend_30d', 'permanent_ban', 'content_removal', 'escalate_law_enforcement', 'escalate_human_review')")
    op.execute("CREATE TYPE content_type AS ENUM ('message', 'post', 'listing', 'profile', 'comment', 'review', 'other')")
    op.execute("CREATE TYPE report_source AS ENUM ('user', 'automod', 'proactive_scan')")
    
    # Create reports table
    op.create_table('reports',
        sa.Column('id', postgresql.UUID(as_uuid=False), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('reporter_user_id', sa.String(length=100), nullable=False),
        sa.Column('reported_user_id', sa.String(length=100), nullable=False),
        sa.Column('reported_content_id', sa.String(length=100), nullable=True),
        sa.Column('reported_content_type', postgresql.ENUM('message', 'post', 'listing', 'profile', 'comment', 'review', 'other', name='content_type', create_type=False), nullable=True),
        sa.Column('report_text', sa.Text(), nullable=False),
        sa.Column('reported_content_text', sa.Text(), nullable=True),
        sa.Column('report_source', postgresql.ENUM('user', 'automod', 'proactive_scan', name='report_source', create_type=False), nullable=False),
        sa.Column('status', postgresql.ENUM('submitted', 'triaging', 'triaged', 'human_review', 'action_taken', 'dismissed', 'appealed', name='report_status', create_type=False), nullable=False),
        sa.Column('metadata', postgresql.JSON(astext_type=sa.Text()), server_default='{}', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_reports_created', 'reports', ['created_at'], unique=False)
    op.create_index('idx_reports_reporter', 'reports', ['reporter_user_id'], unique=False)
    op.create_index('idx_reports_reported_user', 'reports', ['reported_user_id'], unique=False)
    op.create_index('idx_reports_status', 'reports', ['status'], unique=False)
    
    # Create triage_results table
    op.create_table('triage_results',
        sa.Column('id', postgresql.UUID(as_uuid=False), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('report_id', postgresql.UUID(as_uuid=False), nullable=False),
        sa.Column('primary_category', postgresql.ENUM('fraud_scam', 'harassment_bullying', 'hate_speech', 'spam_inauthentic', 'violence_threats', 'csam_child_safety', 'ip_violation', 'other', name='abuse_category', create_type=False), nullable=False),
        sa.Column('secondary_category', postgresql.ENUM('fraud_scam', 'harassment_bullying', 'hate_speech', 'spam_inauthentic', 'violence_threats', 'csam_child_safety', 'ip_violation', 'other', name='abuse_category', create_type=False), nullable=True),
        sa.Column('category_confidence', sa.DECIMAL(precision=4, scale=3), nullable=False),
        sa.Column('category_reasoning', sa.Text(), nullable=False),
        sa.Column('severity', postgresql.ENUM('P0_critical', 'P1_high', 'P2_medium', 'P3_low', 'P4_informational', name='severity_level', create_type=False), nullable=False),
        sa.Column('severity_confidence', sa.DECIMAL(precision=4, scale=3), nullable=False),
        sa.Column('severity_reasoning', sa.Text(), nullable=False),
        sa.Column('priority_score', sa.Integer(), nullable=False),
        sa.Column('recommended_action', postgresql.ENUM('no_action', 'warn_user', 'restrict_feature', 'temp_suspend_24h', 'temp_suspend_7d', 'temp_suspend_30d', 'permanent_ban', 'content_removal', 'escalate_law_enforcement', 'escalate_human_review', name='recommended_action', create_type=False), nullable=False),
        sa.Column('action_confidence', sa.DECIMAL(precision=4, scale=3), nullable=False),
        sa.Column('action_justification', sa.Text(), nullable=False),
        sa.Column('policy_citations', postgresql.JSON(astext_type=sa.Text()), server_default='[]', nullable=False),
        sa.Column('grounding_score', sa.DECIMAL(precision=4, scale=3), nullable=True),
        sa.Column('model_used', sa.String(length=50), nullable=False),
        sa.Column('total_tokens_used', sa.Integer(), nullable=False),
        sa.Column('total_latency_ms', sa.Integer(), nullable=False),
        sa.Column('pipeline_version', sa.String(length=20), nullable=False),
        sa.Column('guardrails_triggered', postgresql.JSON(astext_type=sa.Text()), server_default='[]', nullable=False),
        sa.Column('requires_human_review', sa.Boolean(), server_default='false', nullable=False),
        sa.Column('human_review_reason', sa.Text(), nullable=True),
        sa.Column('is_auto_actionable', sa.Boolean(), server_default='false', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'), nullable=False),
        sa.ForeignKeyConstraint(['report_id'], ['reports.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('report_id')
    )
    op.create_index('idx_triage_category', 'triage_results', ['primary_category'], unique=False)
    op.create_index('idx_triage_severity', 'triage_results', ['severity'], unique=False)
    op.create_index('idx_triage_requires_review', 'triage_results', ['requires_human_review'], unique=False, postgresql_where='requires_human_review = true')
    
    # Create policy_documents table
    op.create_table('policy_documents',
        sa.Column('id', postgresql.UUID(as_uuid=False), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('name', sa.String(length=200), nullable=False),
        sa.Column('category', postgresql.ENUM('fraud_scam', 'harassment_bullying', 'hate_speech', 'spam_inauthentic', 'violence_threats', 'csam_child_safety', 'ip_violation', 'other', name='abuse_category', create_type=False), nullable=True),
        sa.Column('source_text', sa.Text(), nullable=False),
        sa.Column('version', sa.String(length=20), server_default='1.0', nullable=False),
        sa.Column('is_active', sa.Boolean(), server_default='true', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_policy_docs_active', 'policy_documents', ['is_active'], unique=False)
    op.create_index('idx_policy_docs_category', 'policy_documents', ['category'], unique=False)
    
    # Create audit_logs table
    op.create_table('audit_logs',
        sa.Column('id', postgresql.UUID(as_uuid=False), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('report_id', postgresql.UUID(as_uuid=False), nullable=True),
        sa.Column('event_type', sa.String(length=100), nullable=False),
        sa.Column('actor', sa.String(length=100), nullable=False),
        sa.Column('details', postgresql.JSON(astext_type=sa.Text()), server_default='{}', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'), nullable=False),
        sa.ForeignKeyConstraint(['report_id'], ['reports.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_audit_actor', 'audit_logs', ['actor', 'created_at'], unique=False)
    op.create_index('idx_audit_event', 'audit_logs', ['event_type', 'created_at'], unique=False)
    op.create_index('idx_audit_report', 'audit_logs', ['report_id', 'created_at'], unique=False)
    
    # Create user_report_history table
    op.create_table('user_report_history',
        sa.Column('user_id', sa.String(length=100), nullable=False),
        sa.Column('role', sa.String(length=20), nullable=False),
        sa.Column('total_reports', sa.Integer(), server_default='0', nullable=False),
        sa.Column('upheld_reports', sa.Integer(), server_default='0', nullable=False),
        sa.Column('categories_seen', postgresql.ARRAY(postgresql.ENUM('fraud_scam', 'harassment_bullying', 'hate_speech', 'spam_inauthentic', 'violence_threats', 'csam_child_safety', 'ip_violation', 'other', name='abuse_category', create_type=False)), server_default='{}', nullable=False),
        sa.Column('last_report_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('risk_score', sa.DECIMAL(precision=4, scale=3), server_default='0.000', nullable=False),
        sa.PrimaryKeyConstraint('user_id', 'role')
    )


def downgrade() -> None:
    op.drop_table('user_report_history')
    op.drop_index('idx_audit_report', table_name='audit_logs')
    op.drop_index('idx_audit_event', table_name='audit_logs')
    op.drop_index('idx_audit_actor', table_name='audit_logs')
    op.drop_table('audit_logs')
    op.drop_index('idx_policy_docs_category', table_name='policy_documents')
    op.drop_index('idx_policy_docs_active', table_name='policy_documents')
    op.drop_table('policy_documents')
    op.drop_index('idx_triage_requires_review', table_name='triage_results')
    op.drop_index('idx_triage_severity', table_name='triage_results')
    op.drop_index('idx_triage_category', table_name='triage_results')
    op.drop_table('triage_results')
    op.drop_index('idx_reports_status', table_name='reports')
    op.drop_index('idx_reports_reported_user', table_name='reports')
    op.drop_index('idx_reports_reporter', table_name='reports')
    op.drop_index('idx_reports_created', table_name='reports')
    op.drop_table('reports')
    
    # Drop enum types
    op.execute('DROP TYPE IF EXISTS report_source')
    op.execute('DROP TYPE IF EXISTS content_type')
    op.execute('DROP TYPE IF EXISTS recommended_action')
    op.execute('DROP TYPE IF EXISTS report_status')
    op.execute('DROP TYPE IF EXISTS severity_level')
    op.execute('DROP TYPE IF EXISTS abuse_category')
