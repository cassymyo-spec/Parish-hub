"""Row-level security for first communions, ordinations, guild terms and officers."""
from importlib import import_module

from django.db import migrations

TABLES = ["sacraments_firstcommunion", "sacraments_ordination", "guilds_guildterm", "guilds_guildofficer"]


def apply(apps, schema_editor):
    # Reuse the original policies, limited to the new tables.
    for name, function in (("0001_postgresql_rls", "enable_rls"), ("0003_hierarchical_rls", "enable_policies")):
        module = import_module(f"access_control.migrations.{name}")
        attr = "TABLES" if function == "enable_rls" else "TENANT_TABLES"
        original = list(getattr(module, attr))
        getattr(module, attr)[:] = TABLES
        try:
            if function == "enable_rls":
                module.enable_rls(apps, schema_editor)
            else:
                tenant_write_guards(schema_editor)
        finally:
            getattr(module, attr)[:] = original


def tenant_write_guards(schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    q = schema_editor.quote_name
    write = ("current_setting('parish_hub.is_platform_admin', true) = '1' OR (current_setting('parish_hub.can_write', true) = '1' "
             "AND parish_id = NULLIF(current_setting('parish_hub.parish_id', true), '')::uuid)")
    with schema_editor.connection.cursor() as cursor:
        for table in TABLES:
            for operation, clause in (("insert", f"WITH CHECK ({write})"), ("update", f"USING ({write}) WITH CHECK ({write})"), ("delete", f"USING ({write})")):
                policy = q(table + "_write_guard_" + operation)
                cursor.execute(f"DROP POLICY IF EXISTS {policy} ON {q(table)}")
                cursor.execute(f"CREATE POLICY {policy} ON {q(table)} AS RESTRICTIVE FOR {operation.upper()} {clause}")


class Migration(migrations.Migration):
    dependencies = [
        ("access_control", "0007_membership_history_rls"),
        ("sacraments", "0003_firstcommunion_ordination"),
        ("guilds", "0003_guildterm_guildofficer_and_more"),
    ]
    operations = [migrations.RunPython(apply, migrations.RunPython.noop)]
