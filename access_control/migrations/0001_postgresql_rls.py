from django.db import migrations


TABLES = [
    "core_outstation",
    "accounts_parishmembership",
    "accounts_activitylog",
    "people_section",
    "people_family",
    "people_congregant",
    "finance_financecategory",
    "finance_financeaccount",
    "finance_financetransaction",
    "sacraments_baptism",
    "sacraments_confirmation",
    "sacraments_marriage",
    "guilds_guild",
    "guilds_guildmembership",
]


def enable_rls(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    q = schema_editor.quote_name
    with schema_editor.connection.cursor() as cursor:
        for table in TABLES:
            cursor.execute("SELECT to_regclass(%s)", [table])
            if cursor.fetchone()[0] is None:
                continue
            policy = f"{table}_tenant_isolation"
            cursor.execute(f"ALTER TABLE {q(table)} ENABLE ROW LEVEL SECURITY")
            cursor.execute(f"ALTER TABLE {q(table)} FORCE ROW LEVEL SECURITY")
            cursor.execute(f"DROP POLICY IF EXISTS {q(policy)} ON {q(table)}")
            cursor.execute(
                f"CREATE POLICY {q(policy)} ON {q(table)} FOR ALL "
                "USING (parish_id = ANY(COALESCE(string_to_array(NULLIF(current_setting('parish_hub.parish_ids', true), ''), ',')::uuid[], ARRAY[]::uuid[])) "
                "OR current_setting('parish_hub.is_platform_admin', true) = '1' "
                "OR (parish_id IS NULL AND actor_id = NULLIF(current_setting('parish_hub.user_id', true), '')::uuid)) "
                "WITH CHECK (parish_id = ANY(COALESCE(string_to_array(NULLIF(current_setting('parish_hub.parish_ids', true), ''), ',')::uuid[], ARRAY[]::uuid[])) "
                "OR current_setting('parish_hub.is_platform_admin', true) = '1' "
                "OR (parish_id IS NULL AND actor_id = NULLIF(current_setting('parish_hub.user_id', true), '')::uuid))"
                if table == "accounts_activitylog" else
                f"CREATE POLICY {q(policy)} ON {q(table)} FOR ALL "
                "USING (parish_id = ANY(COALESCE(string_to_array(NULLIF(current_setting('parish_hub.parish_ids', true), ''), ',')::uuid[], ARRAY[]::uuid[])) "
                "OR current_setting('parish_hub.is_platform_admin', true) = '1') "
                "WITH CHECK (parish_id = ANY(COALESCE(string_to_array(NULLIF(current_setting('parish_hub.parish_ids', true), ''), ',')::uuid[], ARRAY[]::uuid[])) "
                "OR current_setting('parish_hub.is_platform_admin', true) = '1')"
            )


def disable_rls(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    q = schema_editor.quote_name
    with schema_editor.connection.cursor() as cursor:
        for table in TABLES:
            cursor.execute("SELECT to_regclass(%s)", [table])
            if cursor.fetchone()[0] is None:
                continue
            cursor.execute(f"DROP POLICY IF EXISTS {q(table + '_tenant_isolation')} ON {q(table)}")
            cursor.execute(f"ALTER TABLE {q(table)} NO FORCE ROW LEVEL SECURITY")
            cursor.execute(f"ALTER TABLE {q(table)} DISABLE ROW LEVEL SECURITY")


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0008_organization_membership"),
        ("core", "0004_deanery"),
        ("people", "0001_initial"),
        ("finance", "0004_congregant_payments_default_categories"),
        ("sacraments", "0002_baptism_certificate_file_and_more"),
        ("guilds", "0002_guild_advisors"),
    ]
    operations = [migrations.RunPython(enable_rls, disable_rls)]
