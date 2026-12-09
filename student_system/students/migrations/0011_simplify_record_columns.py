from django.db import migrations, models


def preserve_accounts(apps, schema_editor):
    database = schema_editor.connection.alias
    Group = apps.get_model('auth', 'Group')
    Membership = apps.get_model('auth', 'User').groups.through
    for model_name, role in (('Students', 'student'), ('Teachers', 'teacher')):
        Model = apps.get_model('students', model_name)
        for record in Model.objects.using(database).exclude(jcr_user_id=None).iterator():
            group, _ = Group.objects.using(database).get_or_create(name=f'sis:{role}:{record.pk}')
            Membership.objects.using(database).get_or_create(group_id=group.pk, user_id=record.jcr_user_id)


def restore_accounts(apps, schema_editor):
    database = schema_editor.connection.alias
    Group = apps.get_model('auth', 'Group')
    Membership = apps.get_model('auth', 'User').groups.through
    for model_name, role in (('Students', 'student'), ('Teachers', 'teacher')):
        Model = apps.get_model('students', model_name)
        for record in Model.objects.using(database).all().iterator():
            name = ' '.join(part.strip() for part in (
                record.jcr_first_name, record.jcr_middle_name, record.jcr_last_name,
            ) if part.strip())
            membership = Membership.objects.using(database).filter(group__name=f'sis:{role}:{record.pk}').first()
            Model.objects.using(database).filter(pk=record.pk).update(
                jcr_name=name, jcr_user_id=membership.user_id if membership else None,
            )
        Group.objects.using(database).filter(name__startswith=f'sis:{role}:').delete()


class Migration(migrations.Migration):
    dependencies = [
        ('students', '0010_teacher_subject'),
        ('auth', '0012_alter_user_first_name_max_length'),
    ]

    operations = [
        migrations.RunPython(preserve_accounts, restore_accounts),
        migrations.RemoveField(model_name='students', name='jcr_name'),
        migrations.RemoveField(model_name='students', name='jcr_user'),
        migrations.RemoveField(model_name='teachers', name='jcr_name'),
        migrations.RemoveField(model_name='teachers', name='jcr_user'),
        migrations.RemoveField(model_name='teachers', name='jcr_subject'),
        migrations.AlterField(
            model_name='students', name='jcr_student_id',
            field=models.CharField('student ID', db_column='jcr_student__id', max_length=20, unique=True, editable=False, blank=True),
        ),
    ]
