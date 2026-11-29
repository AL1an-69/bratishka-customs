from django.db import migrations


def create_cursor(apps, schema_editor):
    cursor = apps.get_model('garage', 'AssignmentCursor')
    cursor.objects.using(schema_editor.connection.alias).get_or_create(pk=1)


def remove_cursor(apps, schema_editor):
    cursor = apps.get_model('garage', 'AssignmentCursor')
    cursor.objects.using(schema_editor.connection.alias).filter(pk=1).delete()


class Migration(migrations.Migration):
    dependencies = [('garage', '0001_initial')]

    operations = [migrations.RunPython(create_cursor, remove_cursor)]
