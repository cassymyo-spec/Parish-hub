from django.db import migrations

def apply(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql": return
    q = schema_editor.quote_name
    with schema_editor.connection.cursor() as c:
        c.execute("ALTER TABLE communications_announcement ENABLE ROW LEVEL SECURITY")
        c.execute("ALTER TABLE communications_announcement FORCE ROW LEVEL SECURITY")
        c.execute("ALTER TABLE communications_notification ENABLE ROW LEVEL SECURITY")
        c.execute("ALTER TABLE communications_notification FORCE ROW LEVEL SECURITY")
        user = "NULLIF(current_setting('parish_hub.user_id', true), '')::uuid"
        parish_ids = "COALESCE(string_to_array(NULLIF(current_setting('parish_hub.parish_ids', true), ''), ',')::uuid[], ARRAY[]::uuid[])"
        scope = f"(parish_id = ANY({parish_ids}) OR outstation_id IN (SELECT id FROM core_outstation WHERE parish_id = ANY({parish_ids})) OR deanery_id IN (SELECT deanery_id FROM core_parish WHERE id = ANY({parish_ids})) OR diocese_id IN (SELECT diocese_id FROM core_parish WHERE id = ANY({parish_ids})) OR current_setting('parish_hub.is_platform_admin', true) = '1')"
        c.execute(f"CREATE POLICY communications_announcement_select ON communications_announcement FOR SELECT USING {scope}")
        write = "current_setting('parish_hub.is_platform_admin', true) = '1' OR (current_setting('parish_hub.can_write', true) = '1' AND (parish_id = NULLIF(current_setting('parish_hub.parish_id', true), '')::uuid OR outstation_id IN (SELECT id FROM core_outstation WHERE parish_id = NULLIF(current_setting('parish_hub.parish_id', true), '')::uuid)))"
        c.execute(f"CREATE POLICY communications_announcement_insert ON communications_announcement FOR INSERT WITH CHECK ({write})")
        c.execute(f"CREATE POLICY communications_announcement_update ON communications_announcement FOR UPDATE USING ({write}) WITH CHECK ({write})")
        c.execute(f"CREATE POLICY communications_announcement_delete ON communications_announcement FOR DELETE USING (current_setting('parish_hub.is_platform_admin', true) = '1')")
        c.execute(f"CREATE POLICY communications_notification_select ON communications_notification FOR SELECT USING (recipient_id = {user} OR announcement_id IN (SELECT id FROM communications_announcement WHERE created_by_id = {user}) OR current_setting('parish_hub.is_platform_admin', true) = '1')")
        c.execute(f"CREATE POLICY communications_notification_insert ON communications_notification FOR INSERT WITH CHECK (announcement_id IN (SELECT id FROM communications_announcement WHERE created_by_id = {user}) OR current_setting('parish_hub.is_platform_admin', true) = '1')")
        c.execute(f"CREATE POLICY communications_notification_update ON communications_notification FOR UPDATE USING (recipient_id = {user} OR announcement_id IN (SELECT id FROM communications_announcement WHERE created_by_id = {user}) OR current_setting('parish_hub.is_platform_admin', true) = '1') WITH CHECK (recipient_id = {user} OR announcement_id IN (SELECT id FROM communications_announcement WHERE created_by_id = {user}) OR current_setting('parish_hub.is_platform_admin', true) = '1')")
        c.execute("CREATE POLICY communications_notification_delete ON communications_notification FOR DELETE USING (current_setting('parish_hub.is_platform_admin', true) = '1')")

def reverse(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql": return
    with schema_editor.connection.cursor() as c:
        for table, policies in [("communications_announcement", ["select", "insert", "update", "delete"]), ("communications_notification", ["select", "insert", "update", "delete"])]:
            for policy in policies: c.execute(f"DROP POLICY IF EXISTS {table}_{policy} ON {table}")
        c.execute("ALTER TABLE communications_notification NO FORCE ROW LEVEL SECURITY")
        c.execute("ALTER TABLE communications_notification DISABLE ROW LEVEL SECURITY")
        c.execute("ALTER TABLE communications_announcement NO FORCE ROW LEVEL SECURITY")
        c.execute("ALTER TABLE communications_announcement DISABLE ROW LEVEL SECURITY")

class Migration(migrations.Migration):
    dependencies = [("communications", "0001_initial"), ("access_control", "0003_hierarchical_rls")]
    operations = [migrations.RunPython(apply, reverse)]
