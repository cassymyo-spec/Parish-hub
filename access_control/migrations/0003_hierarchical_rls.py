"""Tighten RLS for hierarchy metadata and read-only organisational memberships."""
from django.db import migrations

TENANT_TABLES = [
    "core_outstation", "accounts_parishmembership", "accounts_activitylog",
    "people_section", "people_family", "people_congregant",
    "finance_financecategory", "finance_financeaccount", "finance_financetransaction",
    "sacraments_baptism", "sacraments_confirmation", "sacraments_marriage",
    "guilds_guild", "guilds_guildmembership",
]


def exists(cursor, table):
    cursor.execute("SELECT to_regclass(%s)", [table])
    return cursor.fetchone()[0] is not None


def enable_policies(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    q = schema_editor.quote_name
    with schema_editor.connection.cursor() as cursor:
        # Existing permissive policies enforce the read tenant set. Restrictive
        # policies additionally prevent deanery/diocese readers from writing.
        write = "current_setting('parish_hub.is_platform_admin', true) = '1' OR (current_setting('parish_hub.can_write', true) = '1' AND parish_id = NULLIF(current_setting('parish_hub.parish_id', true), '')::uuid)"
        for table in TENANT_TABLES:
            if not exists(cursor, table):
                continue
            table_write = write
            if table == "accounts_activitylog":
                table_write = "current_setting('parish_hub.is_platform_admin', true) = '1' OR (actor_id = NULLIF(current_setting('parish_hub.user_id', true), '')::uuid AND parish_id IS NULL) OR (current_setting('parish_hub.can_write', true) = '1' AND parish_id = NULLIF(current_setting('parish_hub.parish_id', true), '')::uuid)"
            for operation, clause in (("insert", f"WITH CHECK ({table_write})"), ("update", f"USING ({table_write}) WITH CHECK ({table_write})"), ("delete", f"USING ({table_write})")):
                policy = table + "_write_guard_" + operation
                cursor.execute(f"DROP POLICY IF EXISTS {q(policy)} ON {q(table)}")
                cursor.execute(f"CREATE POLICY {q(policy)} ON {q(table)} AS RESTRICTIVE FOR {operation.upper()} {clause}")

        # Organisation memberships are visible to their owner, not to other
        # parish users. Only platform administrators may change them.
        table = "accounts_organizationmembership"
        if exists(cursor, table):
            cursor.execute(f"ALTER TABLE {q(table)} ENABLE ROW LEVEL SECURITY")
            cursor.execute(f"ALTER TABLE {q(table)} FORCE ROW LEVEL SECURITY")
            for suffix in ("select", "insert", "update", "delete"):
                cursor.execute(f"DROP POLICY IF EXISTS {q(table + '_tenant_' + suffix)} ON {q(table)}")
            own = "user_id = NULLIF(current_setting('parish_hub.user_id', true), '')::uuid OR current_setting('parish_hub.is_platform_admin', true) = '1'"
            admin = "current_setting('parish_hub.is_platform_admin', true) = '1'"
            cursor.execute(f"CREATE POLICY {q(table + '_tenant_select')} ON {q(table)} FOR SELECT USING ({own})")
            cursor.execute(f"CREATE POLICY {q(table + '_tenant_insert')} ON {q(table)} FOR INSERT WITH CHECK ({admin})")
            cursor.execute(f"CREATE POLICY {q(table + '_tenant_update')} ON {q(table)} FOR UPDATE USING ({admin}) WITH CHECK ({admin})")
            cursor.execute(f"CREATE POLICY {q(table + '_tenant_delete')} ON {q(table)} FOR DELETE USING ({admin})")

        # accounts_user intentionally remains under the central application
        # policy: anonymous login and password-reset flows must be able to
        # resolve a candidate account before an authenticated user context exists.
        # Operational user-list/detail endpoints are still scoped by visible_users().

        # Role rows are resolved by the authentication backend before a
        # request's parish scope is known, so they remain protected by the
        # central application policy rather than PostgreSQL RLS.

        # Diocese, deanery and parish metadata must follow the same hierarchy.
        hierarchy = {
            "core_parish": (
                "id = ANY(COALESCE(string_to_array(NULLIF(current_setting('parish_hub.parish_ids', true), ''), ',')::uuid[], ARRAY[]::uuid[])) "
                "OR id IN (SELECT parish_id FROM accounts_parishmembership WHERE user_id = NULLIF(current_setting('parish_hub.user_id', true), '')::uuid AND is_active) "
                "OR diocese_id IN (SELECT diocese_id FROM accounts_organizationmembership WHERE user_id = NULLIF(current_setting('parish_hub.user_id', true), '')::uuid AND scope_type = 'diocese' AND is_active) "
                "OR deanery_id IN (SELECT deanery_id FROM accounts_organizationmembership WHERE user_id = NULLIF(current_setting('parish_hub.user_id', true), '')::uuid AND scope_type = 'deanery' AND is_active) "
                "OR diocese_id IN (SELECT diocese_id FROM core_diocese_overseers WHERE user_id = NULLIF(current_setting('parish_hub.user_id', true), '')::uuid) "
                "OR current_setting('parish_hub.is_platform_admin', true) = '1'"
            ),
            "core_deanery": (
                "id IN (SELECT deanery_id FROM core_parish WHERE id = ANY(COALESCE(string_to_array(NULLIF(current_setting('parish_hub.parish_ids', true), ''), ',')::uuid[], ARRAY[]::uuid[]))) "
                "OR id IN (SELECT deanery_id FROM accounts_organizationmembership WHERE user_id = NULLIF(current_setting('parish_hub.user_id', true), '')::uuid AND scope_type = 'deanery' AND is_active) "
                "OR diocese_id IN (SELECT diocese_id FROM accounts_organizationmembership WHERE user_id = NULLIF(current_setting('parish_hub.user_id', true), '')::uuid AND scope_type = 'diocese' AND is_active) "
                "OR diocese_id IN (SELECT diocese_id FROM core_diocese_overseers WHERE user_id = NULLIF(current_setting('parish_hub.user_id', true), '')::uuid) "
                "OR current_setting('parish_hub.is_platform_admin', true) = '1'"
            ),
            "core_diocese": (
                "id IN (SELECT diocese_id FROM core_parish WHERE id = ANY(COALESCE(string_to_array(NULLIF(current_setting('parish_hub.parish_ids', true), ''), ',')::uuid[], ARRAY[]::uuid[]))) "
                "OR id IN (SELECT diocese_id FROM accounts_organizationmembership WHERE user_id = NULLIF(current_setting('parish_hub.user_id', true), '')::uuid AND scope_type = 'diocese' AND is_active) "
                "OR id IN (SELECT diocese_id FROM core_diocese_overseers WHERE user_id = NULLIF(current_setting('parish_hub.user_id', true), '')::uuid) "
                "OR current_setting('parish_hub.is_platform_admin', true) = '1'"
            ),
        }
        for table, read_scope in hierarchy.items():
            if not exists(cursor, table):
                continue
            cursor.execute(f"ALTER TABLE {q(table)} ENABLE ROW LEVEL SECURITY")
            cursor.execute(f"ALTER TABLE {q(table)} FORCE ROW LEVEL SECURITY")
            policy = table + "_hierarchy_select"
            cursor.execute(f"DROP POLICY IF EXISTS {q(policy)} ON {q(table)}")
            cursor.execute(f"CREATE POLICY {q(policy)} ON {q(table)} FOR SELECT USING ({read_scope})")
            if table == "core_parish":
                write_scope = "current_setting('parish_hub.is_platform_admin', true) = '1' OR (current_setting('parish_hub.can_write', true) = '1' AND id = NULLIF(current_setting('parish_hub.parish_id', true), '')::uuid)"
            else:
                write_scope = "current_setting('parish_hub.is_platform_admin', true) = '1'"
            for operation, clause in (("insert", f"WITH CHECK ({write_scope})"), ("update", f"USING ({write_scope}) WITH CHECK ({write_scope})"), ("delete", f"USING ({write_scope})")):
                cursor.execute(f"CREATE POLICY {q(table + '_hierarchy_' + operation)} ON {q(table)} FOR {operation.upper()} {clause}")

        table = "core_diocese_overseers"
        if exists(cursor, table):
            cursor.execute(f"ALTER TABLE {q(table)} ENABLE ROW LEVEL SECURITY")
            cursor.execute(f"ALTER TABLE {q(table)} FORCE ROW LEVEL SECURITY")
            cursor.execute(f"DROP POLICY IF EXISTS {q(table + '_member_select')} ON {q(table)}")
            cursor.execute(f"DROP POLICY IF EXISTS {q(table + '_platform_write')} ON {q(table)}")
            own = "user_id = NULLIF(current_setting('parish_hub.user_id', true), '')::uuid OR current_setting('parish_hub.is_platform_admin', true) = '1'"
            admin = "current_setting('parish_hub.is_platform_admin', true) = '1'"
            cursor.execute(f"CREATE POLICY {q(table + '_member_select')} ON {q(table)} FOR SELECT USING ({own})")
            cursor.execute(f"CREATE POLICY {q(table + '_platform_write')} ON {q(table)} FOR ALL USING ({admin}) WITH CHECK ({admin})")


def reverse_policies(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    q = schema_editor.quote_name
    with schema_editor.connection.cursor() as cursor:
        for table in TENANT_TABLES:
            for operation in ("insert", "update", "delete"):
                cursor.execute(f"DROP POLICY IF EXISTS {q(table + '_write_guard_' + operation)} ON {q(table)}")
        table = "accounts_organizationmembership"
        if exists(cursor, table):
            for suffix in ("select", "insert", "update", "delete"):
                cursor.execute(f"DROP POLICY IF EXISTS {q(table + '_tenant_' + suffix)} ON {q(table)}")
            cursor.execute(f"ALTER TABLE {q(table)} NO FORCE ROW LEVEL SECURITY")
            cursor.execute(f"ALTER TABLE {q(table)} DISABLE ROW LEVEL SECURITY")
        table = "core_diocese_overseers"
        if exists(cursor, table):
            cursor.execute(f"DROP POLICY IF EXISTS {q(table + '_member_select')} ON {q(table)}")
            cursor.execute(f"DROP POLICY IF EXISTS {q(table + '_platform_write')} ON {q(table)}")
            cursor.execute(f"ALTER TABLE {q(table)} NO FORCE ROW LEVEL SECURITY")
            cursor.execute(f"ALTER TABLE {q(table)} DISABLE ROW LEVEL SECURITY")
        for table in ("core_parish", "core_deanery", "core_diocese"):
            cursor.execute(f"DROP POLICY IF EXISTS {q(table + '_hierarchy_select')} ON {q(table)}")
            for operation in ("insert", "update", "delete"):
                cursor.execute(f"DROP POLICY IF EXISTS {q(table + '_hierarchy_' + operation)} ON {q(table)}")
            cursor.execute(f"ALTER TABLE {q(table)} NO FORCE ROW LEVEL SECURITY")
            cursor.execute(f"ALTER TABLE {q(table)} DISABLE ROW LEVEL SECURITY")


class Migration(migrations.Migration):
    dependencies = [("access_control", "0002_membership_bootstrap_policy")]
    operations = [migrations.RunPython(enable_policies, reverse_policies)]
