from datetime import date
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase

from .accounts import account_record, record_account
from .models import Students, Teachers
from .tests import jcr_student_data, jcr_teacher_data


class AlignedCreationTests(TestCase):
    def test_primary_key_and_school_number_share_one_transactional_counter(self):
        for model, data, id_field in (
            (Students, jcr_student_data, 'jcr_student_id'),
            (Teachers, jcr_teacher_data, 'jcr_teacher_id'),
        ):
            with self.subTest(model=model.__name__):
                first = model.objects.create(**data())
                with self.assertRaises(IntegrityError), transaction.atomic():
                    model.objects.create(**data(2, jcr_email=first.jcr_email))
                rolled_back = None
                try:
                    with transaction.atomic():
                        rolled_back = model.objects.create(**data(2))
                        raise RuntimeError('rollback whole registration')
                except RuntimeError:
                    pass
                self.assertEqual(rolled_back.pk, 2)
                second = model.objects.create(**data(2))
                self.assertEqual((first.pk, second.pk), (1, 2))
                self.assertEqual(int(getattr(second, id_field).rsplit('-', 1)[1]), second.pk)
                self.assertEqual(list(model.objects.values_list('id', flat=True)), [1, 2])


class AlignExistingRecordIDsTests(TransactionTestCase):
    def test_compaction_preserves_record_values_logins_logs_and_tables(self):
        before = [('students', '0012_order_record_columns'), ('admin', '0003_logentry_add_action_flag_choices')]
        after = [('students', '0013_align_primary_and_school_ids')]
        executor = MigrationExecutor(connection)
        try:
            executor.migrate(before)
            apps = executor.loader.project_state(before).apps
            User = apps.get_model('auth', 'User')
            HistoricalGroup = apps.get_model('auth', 'Group')
            Membership = User.groups.through
            ContentType = apps.get_model('contenttypes', 'ContentType')
            LogEntry = apps.get_model('admin', 'LogEntry')
            user = User.objects.create(username='aligned_profile_owner')
            originals = {}
            for name, role, id_field, factory in (
                ('Students', 'student', 'jcr_student_id', jcr_student_data),
                ('Teachers', 'teacher', 'jcr_teacher_id', jcr_teacher_data),
            ):
                Model = apps.get_model('students', name)
                prefix = '26-SC' if role == 'student' else 'T-SC'
                for old_pk, number in ((1, 1), (13, 3), (14, 2)):
                    Model.objects.create(id=old_pk, **factory(number, **{id_field: f'{prefix}-{number:04d}'}))
                originals[role] = {row['jcr_email']: row for row in Model.objects.values()}
                group = HistoricalGroup.objects.create(name=f'sis:{role}:14')
                Membership.objects.create(user_id=user.pk, group_id=group.pk)
                content_type, _ = ContentType.objects.get_or_create(app_label='students', model=name.lower())
                LogEntry.objects.create(user_id=user.pk, content_type_id=content_type.pk, object_id='14', object_repr='Original profile', action_flag=2)
            with connection.cursor() as cursor:
                cursor.execute("SELECT relname, oid FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind = 'r'")
                tables = dict(cursor.fetchall())
            MigrationExecutor(connection).migrate(after)
            apps = MigrationExecutor(connection).loader.project_state(after).apps
            for role, model, id_field in (
                ('student', apps.get_model('students', 'Students'), 'jcr_student_id'),
                ('teacher', apps.get_model('students', 'Teachers'), 'jcr_teacher_id'),
            ):
                self.assertEqual(list(model.objects.values_list('id', flat=True)), [1, 2, 3])
                for row in model.objects.values():
                    original = originals[role][row['jcr_email']]
                    self.assertEqual({k: v for k, v in row.items() if k != 'id'}, {k: v for k, v in original.items() if k != 'id'})
                    self.assertEqual(row['id'], int(row[id_field].rsplit('-', 1)[1]))
                self.assertTrue(Group.objects.filter(name=f'sis:{role}:2').exists())
                self.assertEqual(LogEntry.objects.get(content_type__model=model._meta.model_name).object_id, '2')
            with connection.cursor() as cursor:
                cursor.execute("SELECT relname, oid FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind = 'r'")
                self.assertEqual(dict(cursor.fetchall()), tables)
                for table in ('students', 'teachers'):
                    cursor.execute('SELECT pg_get_serial_sequence(%s, %s)', [table, 'id'])
                    sequence = cursor.fetchone()[0]
                    cursor.execute(f'SELECT nextval(%s)', [sequence])
                    self.assertEqual(cursor.fetchone()[0], 4)
            executor = MigrationExecutor(connection)
            executor.migrate(executor.loader.graph.leaf_nodes())
            for role, model in (('student', Students), ('teacher', Teachers)):
                self.assertEqual(account_record(get_user_model().objects.get(pk=user.pk), role).pk, 2)
                self.assertEqual(record_account(model.objects.get(pk=2)).pk, user.pk)
            with patch('students.models.timezone.localdate', return_value=date(2026, 12, 7)):
                for model, factory, id_field in (
                    (Students, jcr_student_data, 'jcr_student_id'), (Teachers, jcr_teacher_data, 'jcr_teacher_id'),
                ):
                    new = model.objects.create(**factory(4))
                    self.assertEqual(new.pk, 4)
                    self.assertTrue(getattr(new, id_field).endswith('-0004'))
                    with connection.cursor() as cursor:
                        cursor.execute('SELECT nextval(pg_get_serial_sequence(%s, %s))', [model._meta.db_table, 'id'])
                        self.assertEqual(cursor.fetchone()[0], 5)
        finally:
            executor = MigrationExecutor(connection)
            executor.migrate(executor.loader.graph.leaf_nodes())
