from django.db import migrations, models


def jcr_populate_emails(jcr_apps, jcr_schema_editor):
    Students = jcr_apps.get_model('students', 'Students')
    jcr_database = jcr_schema_editor.connection.alias
    jcr_students = Students.objects.using(jcr_database)
    for jcr_id in jcr_students.filter(
        jcr_email__isnull=True,
    ).values_list('pk', flat=True).iterator():
        jcr_students.filter(pk=jcr_id).update(
            jcr_email=f'student-{jcr_id}@example.com',
        )


class Migration(migrations.Migration):
    dependencies = [('students', '0001_initial')]

    operations = [
        migrations.AddField(
            model_name='students',
            name='jcr_email',
            field=models.EmailField(max_length=254, null=True, unique=True),
        ),
        migrations.RunPython(jcr_populate_emails, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='students',
            name='jcr_email',
            field=models.EmailField(max_length=254, unique=True),
        ),
    ]
