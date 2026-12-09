from django.contrib.auth import get_user_model
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase
from django.urls import reverse

from teacher.forms import TeacherForm

from .access import campus_role
from .accounts import account_record, link_account, record_account
from .forms import AccountCreationForm
from .models import Students, Teachers
from .tests import jcr_student_data, jcr_teacher_data


class RecordAccountTests(TestCase):
    def test_editing_identity_fields_preserves_ownership_and_deletion_revokes_access(self):
        user = get_user_model().objects.create_user('recordowner')
        student = Students.objects.create(**jcr_student_data())
        link_account(student, user)
        original_email = student.jcr_email
        student.jcr_email = 'updated@example.com'
        student.jcr_first_name = 'Updated'
        student.save(update_fields=['jcr_email', 'jcr_first_name'])
        self.assertEqual(account_record(user, 'student'), student)
        self.assertEqual(record_account(student), user)
        self.assertEqual(student.full_name, 'Updated Student 1')
        self.assertNotIn(student, AccountCreationForm().fields['student'].queryset)
        student.delete()
        Students.objects.create(**jcr_student_data(2, jcr_email=original_email))
        self.assertIsNone(campus_role(user))
        self.assertFalse(user.groups.filter(name__startswith='sis:').exists())

    def test_full_name_search_works_without_a_stored_full_name(self):
        self.client.force_login(get_user_model().objects.create_user('schemaadmin', is_staff=True))
        for kind, model, data in (
            ('student', Students, jcr_student_data), ('teacher', Teachers, jcr_teacher_data),
        ):
            for index, middle in ((1, ''), (2, 'Ana')):
                record = model.objects.create(**data(
                    index, jcr_first_name='Maria', jcr_middle_name=middle, jcr_last_name='Santos',
                ))
                response = self.client.get(reverse(f'{kind}_list'), {'q': record.full_name})
                self.assertEqual(list(response.context['page_obj']), [record])
        self.assertNotIn('jcr_subject', TeacherForm().fields)


class RecordSchemaMigrationTests(TransactionTestCase):
    def test_existing_tables_records_and_accounts_survive_column_removal(self):
        before = [('students', '0010_teacher_subject')]
        after = [('students', '0011_simplify_record_columns')]
        executor = MigrationExecutor(connection)
        try:
            executor.migrate(before)
            apps = executor.loader.project_state(before).apps
            User = apps.get_model('auth', 'User')
            Student = apps.get_model('students', 'Students')
            Teacher = apps.get_model('students', 'Teachers')
            student_user = User.objects.create(username='preservedstudent')
            teacher_user = User.objects.create(username='preservedteacher')
            student = Student.objects.create(**jcr_student_data(jcr_user=student_user, jcr_name='Sample Student 1'))
            teacher = Teacher.objects.create(**jcr_teacher_data(
                jcr_user=teacher_user, jcr_name='Sample Teacher 1', jcr_subject='Old Subject',
            ))
            originals = {}
            for record in (student, teacher):
                fields = [field.name for field in record._meta.fields
                          if field.name not in ('jcr_user', 'jcr_name', 'jcr_subject')]
                originals[record._meta.db_table] = type(record).objects.values(*fields).get(pk=record.pk)
            with connection.cursor() as cursor:
                cursor.execute("SELECT relname, oid FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind = 'r'")
                tables_before = dict(cursor.fetchall())
            MigrationExecutor(connection).migrate(after)
            # Inspect the models as they existed at this migration.
            apps = MigrationExecutor(connection).loader.project_state(after).apps
            Student = apps.get_model('students', 'Students')
            Teacher = apps.get_model('students', 'Teachers')
            with connection.cursor() as cursor:
                cursor.execute("SELECT relname, oid FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind = 'r'")
                self.assertEqual(dict(cursor.fetchall()), tables_before)
                for model, record in ((Student, student), (Teacher, teacher)):
                    self.assertEqual(model.objects.values(*originals[model._meta.db_table]).get(pk=record.pk), originals[model._meta.db_table])
                    columns = {column.name for column in connection.introspection.get_table_description(cursor, model._meta.db_table)}
                    self.assertEqual(columns, {field.column for field in model._meta.fields})
                    self.assertTrue({'jcr_name', 'jcr_user_id', 'jcr_subject'}.isdisjoint(columns))
            self.assertEqual(Student._meta.get_field('jcr_student_id').column, 'jcr_student__id')
            executor = MigrationExecutor(connection)
            executor.migrate(executor.loader.graph.leaf_nodes())
            self.assertEqual(record_account(Students.objects.get(pk=student.pk)).pk, student_user.pk)
            self.assertEqual(record_account(Teachers.objects.get(pk=teacher.pk)).pk, teacher_user.pk)
            self.assertEqual(campus_role(get_user_model().objects.get(pk=student_user.pk)), 'student')
            self.assertEqual(campus_role(get_user_model().objects.get(pk=teacher_user.pk)), 'teacher')
        finally:
            executor = MigrationExecutor(connection)
            executor.migrate(executor.loader.graph.leaf_nodes())


class RecordColumnOrderTests(TransactionTestCase):
    def test_reordering_preserves_tables_values_constraints_and_primary_keys_in_both_directions(self):
        from importlib import import_module
        migration = import_module('students.migrations.0012_order_record_columns')
        before = [('students', '0011_simplify_record_columns')]
        after = [('students', '0012_order_record_columns')]
        executor = MigrationExecutor(connection)
        try:
            executor.migrate(before)
            apps = executor.loader.project_state(before).apps
            Student = apps.get_model('students', 'Students')
            Teacher = apps.get_model('students', 'Teachers')
            for index, middle in ((1, ''), (2, 'Ana')):
                Student.objects.create(**jcr_student_data(index, jcr_middle_name=middle, jcr_age=None))
                Teacher.objects.create(**jcr_teacher_data(index, jcr_middle_name=middle))
            original_rows = {model: list(model.objects.order_by('pk').values()) for model in (Student, Teacher)}
            with connection.cursor() as cursor:
                cursor.execute("SELECT relname, oid FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind = 'r'")
                original_tables = dict(cursor.fetchall())
                cursor.execute("SELECT conrelid, conname, pg_get_constraintdef(oid, true) FROM pg_constraint WHERE conrelid IN ('public.students'::regclass, 'public.teachers'::regclass) ORDER BY conrelid, conname")
                original_constraints = cursor.fetchall()
            for target, expected in ((after, migration.COLUMN_ORDER), (before, migration.PREVIOUS_ORDER), (after, migration.COLUMN_ORDER)):
                MigrationExecutor(connection).migrate(target)
                with connection.cursor() as cursor:
                    cursor.execute("SELECT relname, oid FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind = 'r'")
                    self.assertEqual(dict(cursor.fetchall()), original_tables)
                    cursor.execute("SELECT conrelid, conname, pg_get_constraintdef(oid, true) FROM pg_constraint WHERE conrelid IN ('public.students'::regclass, 'public.teachers'::regclass) ORDER BY conrelid, conname")
                    self.assertEqual(cursor.fetchall(), original_constraints)
                    for model in (Student, Teacher):
                        cursor.execute(f'SELECT * FROM {connection.ops.quote_name(model._meta.db_table)} LIMIT 0')
                        self.assertEqual([column.name for column in cursor.description], list(expected[model._meta.db_table]))
                        self.assertEqual(list(model.objects.order_by('pk').values()), original_rows[model])
            for model, data in ((Student, jcr_student_data), (Teacher, jcr_teacher_data)):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    model.objects.create(**data(3, jcr_email=data()['jcr_email'].upper()))
                with self.assertRaises(IntegrityError), transaction.atomic():
                    model.objects.create(**data(3, jcr_age=0))
                created = model.objects.create(**data(3))
                self.assertGreater(created.pk, original_rows[model][-1]['id'])
        finally:
            executor = MigrationExecutor(connection)
            executor.migrate(executor.loader.graph.leaf_nodes())
