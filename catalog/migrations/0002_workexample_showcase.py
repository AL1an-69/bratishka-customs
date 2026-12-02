from django.db import migrations, models


def set_demo_media(apps, schema_editor):
    work_examples = apps.get_model('catalog', 'WorkExample').objects.using(schema_editor.connection.alias)
    for pk, title, showcase in (
        (1, 'Осмотр ходовой', 'seven'),
        (2, 'Обслуживание тормозов', 'glam'),
        (3, 'Подготовка к приёмке', 'red_hot'),
    ):
        work_examples.filter(pk=pk, title=title, showcase='').update(showcase=showcase)


class Migration(migrations.Migration):
    dependencies = [
        ('catalog', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='workexample',
            name='showcase',
            field=models.CharField(
                'медиа из демокаталога',
                blank=True,
                choices=[
                    ('red_hot', 'Red Hot Chili Жига'),
                    ('glam', 'Гламурная копейка'),
                    ('seven', 'Гончая семёрка'),
                ],
                max_length=10,
            ),
        ),
        migrations.RunPython(set_demo_media, migrations.RunPython.noop),
    ]
