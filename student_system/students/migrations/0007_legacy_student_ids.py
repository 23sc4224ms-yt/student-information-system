import re

from django.db import migrations


def jcr_convert_legacy_student_ids(apps, schema_editor):
    database = schema_editor.connection.alias
    students = apps.get_model('students', 'Students').objects.using(database)
    sequences = apps.get_model('students', 'StudentIDSequence').objects.using(database)
    if not students.exists():
        return
    # These legacy records were registered before the December 2026 ID update.
    prefix = '26-SC'
    sequences.get_or_create(jcr_prefix=prefix)
    counter = sequences.select_for_update().get(pk=prefix)
    for student_id in students.values_list('jcr_student_id', flat=True).iterator():
        match = re.fullmatch(r'26-SC-([0-9]{4,})', student_id, re.IGNORECASE)
        if match:
            counter.jcr_last_number = max(counter.jcr_last_number, int(match.group(1)))
    for pk in students.filter(jcr_student_id__istartswith='STU-').order_by('pk').values_list('pk', flat=True).iterator():
        counter.jcr_last_number += 1
        students.filter(pk=pk).update(jcr_student_id=f'{prefix}-{counter.jcr_last_number:04d}')
    counter.save(using=database, update_fields=['jcr_last_number'])


class Migration(migrations.Migration):
    dependencies = [
        ('students', '0006_email_names_without_dots'),
    ]

    operations = [
        migrations.RunPython(jcr_convert_legacy_student_ids, migrations.RunPython.noop),
    ]
