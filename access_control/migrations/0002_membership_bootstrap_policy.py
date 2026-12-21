from django.db import migrations


def apply_policy(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    q = schema_editor.quote_name
    table = "accounts_parishmembership"
    policy = table + "_tenant_isolation"
    with schema_editor.connection.cursor() as cursor:
        cursor.execute("SELECT to_regclass(%s)", [table])
        if cursor.fetchone()[0] is None:
            return
        cursor.execute(f"DROP POLICY IF EXISTS {q(policy)} ON {q(table)}")
        cursor.execute(
            f"CREATE POLICY {q(policy)} ON {q(table)} FOR ALL "
            "USING (user_id = NULLIF(current_setting('parish_hub.user_id', true), '')::uuid "
            "OR parish_id = ANY(COALESCE(string_to_array(NULLIF(current_setting('parish_hub.parish_ids', true), ''), ',')::uuid[], ARRAY[]::uuid[])) "
            "OR current_setting('parish_hub.is_platform_admin', true) = '1') "
            "WITH CHECK (parish_id = ANY(COALESCE(string_to_array(NULLIF(current_setting('parish_hub.parish_ids', true), ''), ',')::uuid[], ARRAY[]::uuid[])) "
            "OR current_setting('parish_hub.is_platform_admin', true) = '1')"
        )


def reverse_policy(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    q = schema_editor.quote_name
    table = "accounts_parishmembership"
    policy = table + "_tenant_isolation"
    with schema_editor.connection.cursor() as cursor:
        cursor.execute(f"DROP POLICY IF EXISTS {q(policy)} ON {q(table)}")
        cursor.execute(
            f"CREATE POLICY {q(policy)} ON {q(table)} FOR ALL "
            "USING (parish_id = ANY(COALESCE(string_to_array(NULLIF(current_setting('parish_hub.parish_ids', true), ''), ',')::uuid[], ARRAY[]::uuid[])) "
            "OR current_setting('parish_hub.is_platform_admin', true) = '1') "
            "WITH CHECK (parish_id = ANY(COALESCE(string_to_array(NULLIF(current_setting('parish_hub.parish_ids', true), ''), ',')::uuid[], ARRAY[]::uuid[])) "
            "OR current_setting('parish_hub.is_platform_admin', true) = '1')"
        )


class Migration(migrations.Migration):
    dependencies = [("access_control", "0001_postgresql_rls")]
    operations = [migrations.RunPython(apply_policy, reverse_policy)]
