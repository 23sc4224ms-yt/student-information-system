# Consolidated student schema; email is added by the second migration.

from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
    ]

    operations = [
        migrations.CreateModel(
            name='Students',
            fields=[
                ('id', models.BigAutoField(primary_key=True, serialize=False)),
                ('jcr_name', models.CharField(max_length=150, verbose_name='name')),
                ('jcr_age', models.PositiveSmallIntegerField(blank=True, null=True, verbose_name='age')),
                ('jcr_course', models.CharField(max_length=80)),
            ],
            options={
                'verbose_name': 'student',
                'verbose_name_plural': 'students',
                'db_table': 'students',
                'ordering': ['id'],
            },
        ),
    ]
