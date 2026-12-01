from django.conf import settings
from django.db import migrations


def jcr_remove_email_name_dots(apps, schema_editor):
    database = schema_editor.connection.alias
    users = apps.get_model(settings.AUTH_USER_MODEL).objects.using(database)
    records = []
    for model_name in ('Students', 'Teachers'):
        manager = apps.get_model('students', model_name).objects.using(database)
        records.extend((manager, record) for record in manager.order_by('pk'))

    def needs_update(email):
        local, _, domain = email.partition('@')
        return domain.lower() == 'email.com' and '.' in local

    occupied = {record.jcr_email.lower() for _, record in records if not needs_update(record.jcr_email)}
    for manager, record in records:
        old_email = record.jcr_email
        if not needs_update(old_email):
            continue
        local = old_email.partition('@')[0].replace('.', '').lower()
        email = f'{local}@email.com'
        number = 2
        while email in occupied:
            suffix = str(number)
            email = f'{local[:64 - len(suffix)]}{suffix}@email.com'
            number += 1
        occupied.add(email)
        manager.filter(pk=record.pk).update(jcr_email=email)
        if record.jcr_user_id:
            users.filter(pk=record.jcr_user_id, email__iexact=old_email).update(email=email)


class Migration(migrations.Migration):
    dependencies = [
        ('students', '0005_teacher_ids_named_emails'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RunPython(jcr_remove_email_name_dots, migrations.RunPython.noop),
    ]
