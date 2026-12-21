"""Protect meeting records using the same hierarchical tenant boundary."""
from django.db import migrations

TABLES = ["meetings_meeting", "meetings_meetingagendaitem", "meetings_meetingattendance", "meetings_meetingminutes", "meetings_meetingminutesrevision", "meetings_resolution", "meetings_actionitem"]

def apply(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    q = schema_editor.quote_name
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
    with schema_editor.connection.cursor() as cursor:
        table = "meetings_meeting"
        cursor.execute(f"ALTER TABLE {q(table)} ENABLE ROW LEVEL SECURITY")
        cursor.execute(f"ALTER TABLE {q(table)} FORCE ROW LEVEL SECURITY")
        for suffix in ("select", "insert", "update", "delete"):
            cursor.execute(f"DROP POLICY IF EXISTS {q(table + '_scope_' + suffix)} ON {q(table)}")
        cursor.execute(f"CREATE POLICY {q(table + '_scope_select')} ON {q(table)} FOR SELECT USING ({read_scope})")
        cursor.execute(f"CREATE POLICY {q(table + '_scope_insert')} ON {q(table)} FOR INSERT WITH CHECK ({write_scope})")
        cursor.execute(f"CREATE POLICY {q(table + '_scope_update')} ON {q(table)} FOR UPDATE USING ({write_scope}) WITH CHECK ({write_scope})")
        cursor.execute(f"CREATE POLICY {q(table + '_scope_delete')} ON {q(table)} FOR DELETE USING ({write_scope})")
        for table in TABLES[1:]:
            parent_read = f"meeting_id IN (SELECT id FROM meetings_meeting WHERE {read_scope})"
            parent_write = f"meeting_id IN (SELECT id FROM meetings_meeting WHERE {write_scope})"
            if table == "meetings_meetingminutes":
                parent_read = f"meeting_id IN (SELECT id FROM meetings_meeting WHERE {read_scope})"
                parent_write = f"meeting_id IN (SELECT id FROM meetings_meeting WHERE {write_scope})"
            cursor.execute(f"ALTER TABLE {q(table)} ENABLE ROW LEVEL SECURITY")
            cursor.execute(f"ALTER TABLE {q(table)} FORCE ROW LEVEL SECURITY")
            for suffix in ("select", "insert", "update", "delete"):
                cursor.execute(f"DROP POLICY IF EXISTS {q(table + '_scope_' + suffix)} ON {q(table)}")
            cursor.execute(f"CREATE POLICY {q(table + '_scope_select')} ON {q(table)} FOR SELECT USING ({parent_read})")
            cursor.execute(f"CREATE POLICY {q(table + '_scope_insert')} ON {q(table)} FOR INSERT WITH CHECK ({parent_write})")
            cursor.execute(f"CREATE POLICY {q(table + '_scope_update')} ON {q(table)} FOR UPDATE USING ({parent_write}) WITH CHECK ({parent_write})")
            cursor.execute(f"CREATE POLICY {q(table + '_scope_delete')} ON {q(table)} FOR DELETE USING ({parent_write})")

def unapply(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    q = schema_editor.quote_name
    with schema_editor.connection.cursor() as cursor:
        for table in TABLES:
            for suffix in ("select", "insert", "update", "delete"):
                cursor.execute(f"DROP POLICY IF EXISTS {q(table + '_scope_' + suffix)} ON {q(table)}")
            cursor.execute(f"ALTER TABLE {q(table)} NO FORCE ROW LEVEL SECURITY")
            cursor.execute(f"ALTER TABLE {q(table)} DISABLE ROW LEVEL SECURITY")

class Migration(migrations.Migration):
    dependencies = [("meetings", "0001_initial"), ("access_control", "0004_governance_rls")]
    operations = [migrations.RunPython(apply, unapply)]
