"""Admin activity monitor, database change journal, password reset and user presence.

Revision ID: 0005_admin_monitoring_security
Revises: 0004_repair_inspection_media_entry_link
"""
from alembic import op
import sqlalchemy as sa

revision = "0005_admin_monitoring_security"
down_revision = "0004_repair_inspection_media_entry_link"
branch_labels = None
depends_on = None

# Journal deliberately NEVER stores row values (which could be private or secret).
# A trigger is installed on existing public business tables. A later migration
# introducing new business tables must call the installation block again.
TRIGGER_FUNCTION = r"""
CREATE OR REPLACE FUNCTION public.mch_capture_db_change() RETURNS trigger
LANGUAGE plpgsql SECURITY INVOKER AS $$
DECLARE
    old_data jsonb;
    new_data jsonb;
    cols jsonb;
    keyval text;
    userval text;
BEGIN
    IF TG_OP = 'INSERT' THEN
        new_data := to_jsonb(NEW);
        cols := (SELECT COALESCE(jsonb_agg(k ORDER BY k), '[]'::jsonb)
                 FROM jsonb_object_keys(new_data) AS k
                 WHERE lower(k) NOT IN ('password_hash', 'refresh_token_hash', 'token_hash', 'secret_key'));
        keyval := COALESCE(new_data->>'id', new_data->>'uuid');
    ELSIF TG_OP = 'DELETE' THEN
        old_data := to_jsonb(OLD);
        cols := '[]'::jsonb;
        keyval := COALESCE(old_data->>'id', old_data->>'uuid');
    ELSE
        old_data := to_jsonb(OLD);
        new_data := to_jsonb(NEW);
        cols := (SELECT COALESCE(jsonb_agg(k ORDER BY k), '[]'::jsonb)
                 FROM jsonb_object_keys(new_data) AS k
                 WHERE new_data->k IS DISTINCT FROM old_data->k
                   AND lower(k) NOT IN ('password_hash', 'refresh_token_hash', 'token_hash', 'secret_key'));
        keyval := COALESCE(new_data->>'id', new_data->>'uuid');
        IF cols = '[]'::jsonb THEN RETURN NULL; END IF;
    END IF;
    userval := current_setting('app.actor_user_id', true);
    INSERT INTO public.db_change_events(table_name, operation, record_key, changed_fields, actor_user_id, created_at)
    VALUES (TG_TABLE_NAME, TG_OP, LEFT(keyval, 300), cols::json,
            CASE WHEN userval ~ '^[0-9]+$' THEN userval::integer ELSE NULL END,
            clock_timestamp());
    RETURN NULL; -- AFTER row trigger
END;
$$;
"""

EXCLUDED = {
    'alembic_version', 'audit_logs', 'db_change_events', 'user_presence',
    'auth_password_resets', 'user_security_states', 'user_refresh_sessions',
}


def _missing(table_name: str) -> bool:
    return not sa.inspect(op.get_bind()).has_table(table_name, schema='public')


def _ensure_index(table: str, index_name: str, cols: list[str]) -> None:
    inspector = sa.inspect(op.get_bind())
    if index_name not in {i['name'] for i in inspector.get_indexes(table, schema='public')}:
        op.create_index(index_name, table, cols)


def upgrade():
    if _missing('auth_password_resets'):
        op.create_table('auth_password_resets',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('user_id', sa.Integer, sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('token_hash', sa.String(64), nullable=False, unique=True),
        sa.Column('created_at', sa.DateTime, nullable=False),
        sa.Column('expires_at', sa.DateTime, nullable=False),
        sa.Column('used_at', sa.DateTime),
    )
    _ensure_index('auth_password_resets', 'ix_auth_password_resets_user_id', ['user_id'])
    if _missing('user_security_states'):
        op.create_table('user_security_states',
        sa.Column('user_id', sa.Integer, sa.ForeignKey('users.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('password_changed_at', sa.DateTime, nullable=False),
    )
    if _missing('user_presence'):
        op.create_table('user_presence',
        sa.Column('user_id', sa.Integer, sa.ForeignKey('users.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('route', sa.String(200), nullable=False),
        sa.Column('last_seen_at', sa.DateTime, nullable=False),
    )
    if _missing('db_change_events'):
        op.create_table('db_change_events',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('table_name', sa.String(128), nullable=False),
        sa.Column('operation', sa.String(12), nullable=False),
        sa.Column('record_key', sa.Text),
        sa.Column('changed_fields', sa.JSON, nullable=False),
        sa.Column('actor_user_id', sa.Integer),
        sa.Column('created_at', sa.DateTime, nullable=False, server_default=sa.func.now()),
    )
    _ensure_index('db_change_events', 'ix_db_change_events_created_at', ['created_at'])
    _ensure_index('db_change_events', 'ix_db_change_events_actor_user_id', ['actor_user_id'])
    op.execute(TRIGGER_FUNCTION)
    # Existing tables only. Avoid system/security/audit tables and arbitrary
    # schemas. Running on a non-Postgres database is not supported by design.
    bind = op.get_bind()
    tables = bind.execute(sa.text("""SELECT tablename FROM pg_tables
        WHERE schemaname='public' AND tablename NOT LIKE 'pg_%'""")).scalars()
    for name in tables:
        if name in EXCLUDED:
            continue
        # Quoted identifier safely escaped; table names are from PG catalog.
        qname = '"' + name.replace('"', '""') + '"'
        op.execute(sa.text(f'DROP TRIGGER IF EXISTS mch_audit_change ON public.{qname}'))
        op.execute(sa.text(f'''CREATE TRIGGER mch_audit_change
            AFTER INSERT OR UPDATE OR DELETE ON public.{qname}
            FOR EACH ROW EXECUTE FUNCTION public.mch_capture_db_change()'''))


def downgrade():
    bind = op.get_bind()
    tables = bind.execute(sa.text("SELECT tablename FROM pg_tables WHERE schemaname='public'")).scalars()
    for name in tables:
        if name in EXCLUDED:
            continue
        qname = '"' + name.replace('"', '""') + '"'
        op.execute(sa.text(f'DROP TRIGGER IF EXISTS mch_audit_change ON public.{qname}'))
    op.execute('DROP FUNCTION IF EXISTS public.mch_capture_db_change()')
    op.drop_index('ix_db_change_events_actor_user_id', table_name='db_change_events')
    op.drop_index('ix_db_change_events_created_at', table_name='db_change_events')
    op.drop_table('db_change_events')
    op.drop_table('user_presence')
    op.drop_table('user_security_states')
    op.drop_index('ix_auth_password_resets_user_id', table_name='auth_password_resets')
    op.drop_table('auth_password_resets')
