from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("events", "0003_alter_automationrule_action_alter_event_type")]

    operations = [
        migrations.AddField(
            model_name="event",
            name="archive_batch",
            field=models.UUIDField(blank=True, editable=False, null=True),
        ),
    ]
