import django.db.models.deletion
import uuid
from django.db import migrations, models

class Migration(migrations.Migration):
    initial = True
    dependencies = [
        ('accounts', '0002_alter_activitylog_action'),
        ('core', '0001_initial'),
        ('people', '0001_initial'),
    ]
    operations = [
        migrations.CreateModel(
            name='Guild',
            fields=[
                ('id', models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False, serialize=False)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('name', models.CharField(max_length=120)),
                ('patron', models.CharField(blank=True, max_length=120)),
                ('age_group', models.CharField(choices=[('children', 'Children'), ('youth', 'Youth'), ('young_adults', 'Young adults'), ('adults', 'Adults'), ('mixed', 'All ages / mixed')], default='mixed', max_length=20)),
                ('description', models.TextField(blank=True)),
                ('leader', models.CharField(blank=True, max_length=120)),
                ('meeting_day', models.CharField(blank=True, max_length=80)),
                ('is_active', models.BooleanField(default=True)),
                ('parish', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='guilds', to='core.parish')),
            ],
            options={'ordering': ['name']},
        ),
        migrations.CreateModel(
            name='GuildMembership',
            fields=[
                ('id', models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False, serialize=False)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('joined_on', models.DateField()),
                ('ended_on', models.DateField(blank=True, null=True)),
                ('status', models.CharField(choices=[('active', 'Active'), ('transferred', 'Transferred'), ('left', 'Left')], default='active', max_length=16)),
                ('notes', models.CharField(blank=True, max_length=255)),
                ('changed_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to='accounts.user')),
                ('congregant', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='guild_memberships', to='people.congregant')),
                ('guild', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='memberships', to='guilds.guild')),
                ('parish', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='guild_memberships', to='core.parish')),
            ],
            options={'ordering': ['-joined_on', 'congregant__last_name']},
        ),
        migrations.AddConstraint(
            model_name='guild',
            constraint=models.UniqueConstraint(fields=('parish', 'name'), name='unique_guild_name_per_parish'),
        ),
        migrations.AddConstraint(
            model_name='guildmembership',
            constraint=models.UniqueConstraint(condition=models.Q(('status', 'active')), fields=('congregant',), name='one_active_guild_per_congregant'),
        ),
    ]
