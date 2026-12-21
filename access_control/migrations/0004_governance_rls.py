"""Apply hierarchical PostgreSQL RLS to governance committees and appointments."""
from django.db import migrations


def apply(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    q = schema_editor.quote_name
    with schema_editor.connection.cursor() as cursor:
        parish_ids = "COALESCE(string_to_array(NULLIF(current_setting('parish_hub.parish_ids', true), ''), ',')::uuid[], ARRAY[]::uuid[])"
        read_scope = (
            f"(scope_type = 'diocese' AND diocese_id IN (SELECT diocese_id FROM core_parish WHERE id = ANY({parish_ids}))) "
            f"OR (scope_type = 'deanery' AND deanery_id IN (SELECT deanery_id FROM core_parish WHERE id = ANY({parish_ids}))) "
            f"OR (scope_type = 'parish' AND parish_id = ANY({parish_ids})) "
            f"OR (scope_type = 'outstation' AND outstation_id IN (SELECT id FROM core_outstation WHERE parish_id = ANY({parish_ids}))) "
            "OR current_setting('parish_hub.is_platform_admin', true) = '1'"
        )
        write_scope = (
            "current_setting('parish_hub.is_platform_admin', true) = '1' OR "
            "(current_setting('parish_hub.can_write', true) = '1' AND ((scope_type = 'parish' AND parish_id = NULLIF(current_setting('parish_hub.parish_id', true), '')::uuid) "
            "OR (scope_type = 'outstation' AND outstation_id IN (SELECT id FROM core_outstation WHERE parish_id = NULLIF(current_setting('parish_hub.parish_id', true), '')::uuid))))"
        )
        table = "governance_leadershipcommittee"
        cursor.execute(f"ALTER TABLE {q(table)} ENABLE ROW LEVEL SECURITY")
        cursor.execute(f"ALTER TABLE {q(table)} FORCE ROW LEVEL SECURITY")
        for suffix in ("select", "insert", "update", "delete"):
            cursor.execute(f"DROP POLICY IF EXISTS {q(table + '_scope_' + suffix)} ON {q(table)}")
        cursor.execute(f"CREATE POLICY {q(table + '_scope_select')} ON {q(table)} FOR SELECT USING ({read_scope})")
        cursor.execute(f"CREATE POLICY {q(table + '_scope_insert')} ON {q(table)} FOR INSERT WITH CHECK ({write_scope})")
        cursor.execute(f"CREATE POLICY {q(table + '_scope_update')} ON {q(table)} FOR UPDATE USING ({write_scope}) WITH CHECK ({write_scope})")
        cursor.execute(f"CREATE POLICY {q(table + '_scope_delete')} ON {q(table)} FOR DELETE USING ({write_scope})")

        table = "governance_leadershipappointment"
        committee_read = f"committee_id IN (SELECT id FROM governance_leadershipcommittee WHERE {read_scope})"
        committee_write = f"committee_id IN (SELECT id FROM governance_leadershipcommittee WHERE {write_scope})"
        cursor.execute(f"ALTER TABLE {q(table)} ENABLE ROW LEVEL SECURITY")
        cursor.execute(f"ALTER TABLE {q(table)} FORCE ROW LEVEL SECURITY")
        for suffix in ("select", "insert", "update", "delete"):
            cursor.execute(f"DROP POLICY IF EXISTS {q(table + '_scope_' + suffix)} ON {q(table)}")
        cursor.execute(f"CREATE POLICY {q(table + '_scope_select')} ON {q(table)} FOR SELECT USING ({committee_read})")
        cursor.execute(f"CREATE POLICY {q(table + '_scope_insert')} ON {q(table)} FOR INSERT WITH CHECK ({committee_write})")
        cursor.execute(f"CREATE POLICY {q(table + '_scope_update')} ON {q(table)} FOR UPDATE USING ({committee_write}) WITH CHECK ({committee_write})")
        cursor.execute(f"CREATE POLICY {q(table + '_scope_delete')} ON {q(table)} FOR DELETE USING ({committee_write})")

        table = "governance_governancesettings"
        admin = "current_setting('parish_hub.is_platform_admin', true) = '1'"
        authenticated = "NULLIF(current_setting('parish_hub.user_id', true), '') IS NOT NULL OR " + admin
        cursor.execute(f"ALTER TABLE {q(table)} ENABLE ROW LEVEL SECURITY")
        cursor.execute(f"ALTER TABLE {q(table)} FORCE ROW LEVEL SECURITY")
        for suffix in ("select", "insert", "update", "delete"):
            cursor.execute(f"DROP POLICY IF EXISTS {q(table + '_platform_' + suffix)} ON {q(table)}")
        cursor.execute(f"CREATE POLICY {q(table + '_platform_select')} ON {q(table)} FOR SELECT USING ({authenticated})")
        cursor.execute(f"CREATE POLICY {q(table + '_platform_insert')} ON {q(table)} FOR INSERT WITH CHECK ({admin})")
        cursor.execute(f"CREATE POLICY {q(table + '_platform_update')} ON {q(table)} FOR UPDATE USING ({admin}) WITH CHECK ({admin})")
        cursor.execute(f"CREATE POLICY {q(table + '_platform_delete')} ON {q(table)} FOR DELETE USING ({admin})")


def unapply(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    q = schema_editor.quote_name
    with schema_editor.connection.cursor() as cursor:
        for table in ("governance_leadershipcommittee", "governance_leadershipappointment", "governance_governancesettings"):
            prefix = "_platform_" if table.endswith("governancesettings") else "_scope_"
            for suffix in ("select", "insert", "update", "delete"):
                cursor.execute(f"DROP POLICY IF EXISTS {q(table + prefix + suffix)} ON {q(table)}")
            cursor.execute(f"ALTER TABLE {q(table)} NO FORCE ROW LEVEL SECURITY")
            cursor.execute(f"ALTER TABLE {q(table)} DISABLE ROW LEVEL SECURITY")

class Migration(migrations.Migration):
    dependencies = [("access_control", "0003_hierarchical_rls"), ("governance", "0001_initial")]
    operations = [migrations.RunPython(apply, unapply)]
