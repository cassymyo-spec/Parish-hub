"""Keep membership history inside the same parish RLS boundary as people."""
from django.db import migrations


def apply(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    table = "people_membershipevent"
    q = schema_editor.quote_name
    parish_ids = "COALESCE(string_to_array(NULLIF(current_setting('parish_hub.parish_ids', true), ''), ',')::uuid[], ARRAY[]::uuid[])"
    read_scope = f"(parish_id = ANY({parish_ids}) OR current_setting('parish_hub.is_platform_admin', true) = '1')"
    write_scope = "(current_setting('parish_hub.is_platform_admin', true) = '1' OR (current_setting('parish_hub.can_write', true) = '1' AND parish_id = NULLIF(current_setting('parish_hub.parish_id', true), '')::uuid))"
    with schema_editor.connection.cursor() as cursor:
        cursor.execute(f"ALTER TABLE {q(table)} ENABLE ROW LEVEL SECURITY")
        cursor.execute(f"ALTER TABLE {q(table)} FORCE ROW LEVEL SECURITY")
        cursor.execute(f"CREATE POLICY {q(table + '_scope_select')} ON {q(table)} FOR SELECT USING ({read_scope})")
        cursor.execute(f"CREATE POLICY {q(table + '_scope_insert')} ON {q(table)} FOR INSERT WITH CHECK ({write_scope})")
        # History is append-only: no update/delete policies are intentionally created.


def unapply(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    table = "people_membershipevent"
    q = schema_editor.quote_name
    with schema_editor.connection.cursor() as cursor:
        for suffix in ("select", "insert"):
            cursor.execute(f"DROP POLICY IF EXISTS {q(table + '_scope_' + suffix)} ON {q(table)}")
        cursor.execute(f"ALTER TABLE {q(table)} NO FORCE ROW LEVEL SECURITY")
        cursor.execute(f"ALTER TABLE {q(table)} DISABLE ROW LEVEL SECURITY")


class Migration(migrations.Migration):
    dependencies = [("people", "0002_membershipevent"), ("access_control", "0006_records_rls")]
    operations = [migrations.RunPython(apply, unapply)]
