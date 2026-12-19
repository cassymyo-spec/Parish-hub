import django.db.models.deletion
from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [('guilds', '0001_initial')]
    operations = [
        migrations.RemoveField(model_name='guild', name='patron'),
        migrations.AddField(
            model_name='guild', name='advisors',
            field=models.ManyToManyField(blank=True, related_name='advised_guilds', to='people.congregant'),
        ),
    ]
