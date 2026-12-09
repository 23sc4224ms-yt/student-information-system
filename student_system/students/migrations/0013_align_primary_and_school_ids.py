"""Compact existing record IDs and retain ownership of every linked profile."""
import re

from django.db import migrations
from django.utils import timezone


def align_ids(apps, schema_editor):
    database = schema_editor.connection.alias
    Group = apps.get_model('auth', 'Group')
    LogEntry = apps.get_model('admin', 'LogEntry')
    ContentType = apps.get_model('contenttypes', 'ContentType')
    quote = schema_editor.quote_name
    with schema_editor.connection.cursor() as cursor:
        cursor.execute('LOCK TABLE public.students, public.teachers IN ACCESS EXCLUSIVE MODE')
        for model_name, role, field, sequence_name, sequence_key in (
            ('Students', 'student', 'jcr_student_id', 'StudentIDSequence', 'SC'),
            ('Teachers', 'teacher', 'jcr_teacher_id', 'TeacherIDSequence', 'T-SC'),
        ):
            Model = apps.get_model('students', model_name)
            Sequence = apps.get_model('students', sequence_name)
            table = Model._meta.db_table
            cursor.execute('''SELECT conname FROM pg_constraint
                WHERE contype = 'f' AND confrelid = %s::regclass''', [f'public.{table}'])
            if cursor.fetchall():
                raise RuntimeError(f'{table} has external foreign keys; ID alignment needs their mapping first.')
            records = list(Model.objects.using(database).all())

            def school_number(record):
                match = re.search(r'(\d+)$', getattr(record, field))
                return (int(match.group(1)), record.pk) if match else (record.pk, record.pk)

            records.sort(key=school_number)
            expected = {}
            for number, record in enumerate(records, 1):
                prefix = f'{timezone.localdate():%y}-SC' if role == 'student' else 'T-SC'
                if role == 'student':
                    match = re.fullmatch(r'(\d{2}-SC)-\d+', getattr(record, field), re.I)
                    if match:
                        prefix = match.group(1).upper()
                expected[record.pk] = (number, f'{prefix}-{number:04d}')
            prefix = f'sis:{role}:'
            groups = list(Group.objects.using(database).filter(name__startswith=prefix))
            renamed_groups = []
            for group in groups:
                suffix = group.name[len(prefix):]
                if not suffix.isdigit():
                    continue
                old_id = int(suffix)
                temporary = f'sis:align:{role}:{group.pk}'
                Group.objects.using(database).filter(pk=group.pk).update(name=temporary)
                renamed_groups.append((group.pk, old_id))
            content_type = ContentType.objects.using(database).filter(app_label='students', model=model_name.lower()).first()
            logs = LogEntry.objects.using(database).filter(content_type_id=content_type.pk) if content_type else LogEntry.objects.using(database).none()
            for old_id in expected:
                logs.filter(object_id=str(old_id)).update(object_id=f'sis-align:{old_id}')

            offset = max([record.pk for record in records] + [0]) + len(records) + 1
            for index, record in enumerate(records, 1):
                Model.objects.using(database).filter(pk=record.pk).update(**{
                    'id': offset + index, field: f'__sis_tmp_{index}',
                })
            for index, record in enumerate(records, 1):
                new_id, school_id = expected[record.pk]
                Model.objects.using(database).filter(pk=offset + index).update(**{'id': new_id, field: school_id})
                logs.filter(object_id=f'sis-align:{record.pk}').update(object_id=str(new_id))
            for group_id, old_id in renamed_groups:
                name = f'{prefix}{expected[old_id][0]}' if old_id in expected else f'sis:orphan:{role}:{group_id}'
                Group.objects.using(database).filter(pk=group_id).update(name=name)
            if records:
                Sequence.objects.using(database).update_or_create(
                    jcr_prefix=sequence_key, defaults={'jcr_last_number': len(records)},
                )
            else:
                Sequence.objects.using(database).filter(jcr_prefix=sequence_key).update(jcr_last_number=0)
            for record in records:
                new_id, school_id = expected[record.pk]
                updated = Model.objects.using(database).get(pk=new_id)
                for field_object in Model._meta.fields:
                    if field_object.name not in ('id', field):
                        if getattr(updated, field_object.attname) != getattr(record, field_object.attname):
                            raise RuntimeError(f'{table}: record values changed during ID alignment.')
                if getattr(updated, field) != school_id:
                    raise RuntimeError(f'{table}: school ID mismatch.')

        for table in ('students', 'teachers'):
            cursor.execute(f'SELECT COUNT(*) FROM {quote(table)}')
            count = cursor.fetchone()[0]
            cursor.execute('SELECT setval(pg_get_serial_sequence(%s, %s), %s, %s)', [table, 'id', max(count, 1), count > 0])


class Migration(migrations.Migration):
    dependencies = [
        ('students', '0012_order_record_columns'),
        ('admin', '0003_logentry_add_action_flag_choices'),
    ]
    operations = [
        migrations.RunPython(align_ids, migrations.RunPython.noop),
        migrations.AlterModelOptions(name='students',
            options={'ordering': ['id'], 'verbose_name': 'student', 'verbose_name_plural': 'students'}),
        migrations.AlterModelOptions(name='teachers',
            options={'ordering': ['id'], 'verbose_name': 'teacher', 'verbose_name_plural': 'teachers'}),
    ]
