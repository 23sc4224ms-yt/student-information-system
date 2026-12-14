from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.contrib.auth import get_user_model
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import Client, TestCase, TransactionTestCase
from django.urls import reverse

from teacher.forms import TeacherForm
from teacher.models import Teachers

from .forms import StudentForm
from .models import Students, Subject


def jcr_student_data(index=1, **changes):
    data = {
        'jcr_student_id': f'STU-{index:04d}',
        'jcr_first_name': 'Sample', 'jcr_middle_name': '', 'jcr_last_name': f'Student {index}',
        'jcr_address': '123 Sample Street, Manila',
        'jcr_age': 20, 'jcr_email': f'student{index}@example.com',
        'jcr_course': 'BSIT', 'jcr_year_level': 1,
    }
    data.update(changes)
    return data


def jcr_teacher_data(index=1, **changes):
    data = {
        'jcr_teacher_id': f'T-SC-{index:04d}',
        'jcr_first_name': 'Sample', 'jcr_middle_name': '', 'jcr_last_name': f'Teacher {index}',
        'jcr_age': 35, 'jcr_email': f'teacher{index}@example.com',
        'jcr_department': 'Information Technology',
        'jcr_address': '123 Faculty Street, Manila',
    }
    data.update(changes)
    return data


class JCRCrudMixin:
    template_prefix = ''

    def setUp(self):
        self.admin_user = get_user_model().objects.create_user(username='testadmin', is_staff=True)
        self.client.force_login(self.admin_user)
        Subject.objects.get_or_create(jcr_name='Web Development')

    def test_create_and_read_record(self):
        response = self.client.post(reverse(f'{self.kind}_create'), self.data())
        self.assertRedirects(response, reverse(f'{self.kind}_list'))
        record = self.model.objects.get()
        response = self.client.get(reverse(f'{self.kind}_detail', args=[record.pk]))
        self.assertContains(response, record.full_name)
        self.assertContains(response, record.jcr_email)

    def test_update_can_keep_own_id_and_email(self):
        record = self.model.objects.create(**self.data())
        data = self.data(jcr_name='Updated Person')
        data.update(jcr_first_name='Updated', jcr_middle_name='', jcr_last_name='Person')
        response = self.client.post(reverse(f'{self.kind}_update', args=[record.pk]), data)
        self.assertRedirects(response, reverse(f'{self.kind}_list'))
        record.refresh_from_db()
        self.assertEqual(record.full_name, 'Updated Person')
        self.assertEqual(self.model.objects.count(), 1)

    def test_delete_requires_confirmation_then_post(self):
        record = self.model.objects.create(**self.data())
        url = reverse(f'{self.kind}_delete', args=[record.pk])
        response = self.client.get(url)
        self.assertTemplateUsed(response, f'{self.template_prefix}{self.kind}_confirm_delete.html')
        self.assertContains(response, 'Confirm delete')
        self.assertContains(response, 'Cancel, keep record')
        self.assertTrue(self.model.objects.filter(pk=record.pk).exists())
        response = self.client.post(url)
        self.assertRedirects(response, reverse(f'{self.kind}_list'))
        self.assertFalse(self.model.objects.filter(pk=record.pk).exists())

    def test_required_fields_render_errors_without_saving(self):
        response = self.client.post(reverse(f'{self.kind}_create'), {})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'This field is required.')
        self.assertContains(response, 'Your record has not been saved.')
        self.assertEqual(self.model.objects.count(), 0)

    def test_invalid_email_is_rejected(self):
        response = self.client.post(reverse(f'{self.kind}_create'), self.data(jcr_email='not-an-email'))
        self.assertContains(response, 'Enter a valid email address.')
        self.assertEqual(self.model.objects.count(), 0)

    def test_duplicate_email_ignores_case(self):
        self.model.objects.create(**self.data())
        data = self.data(2)
        data[self.id_field] = self.data()[self.id_field].lower()
        data['jcr_email'] = self.data()['jcr_email'].upper()
        form = self.form_class(data=data)
        self.assertFalse(form.is_valid())
        self.assertIn('jcr_email', form.errors)

    def test_age_limits_and_required_age(self):
        for value in ('', 0, -1, 121, 'twenty', '20.5'):
            with self.subTest(age=value):
                form = self.form_class(data=self.data(jcr_age=value))
                self.assertFalse(form.is_valid())
                self.assertIn('jcr_age', form.errors)

    def test_id_format_and_empty_name(self):
        name_field = 'jcr_first_name'
        checks = [(name_field, '   '), (name_field, '12345')]
        for field, value in checks:
            with self.subTest(field=field, value=value):
                form = self.form_class(data=self.data(**{field: value}))
                self.assertFalse(form.is_valid())
                self.assertIn(field, form.errors)

    def test_form_uses_crispy_and_requires_email_without_a_default(self):
        response = self.client.get(reverse(f'{self.kind}_create'))
        self.assertNotContains(response, 'example@email.com')
        self.assertNotContains(response, 'prefilled')
        self.assertContains(response, 'csrfmiddlewaretoken')
        self.assertContains(response, 'class="asteriskField"')
        self.assertContains(response, 'form-control')
        self.assertIn(response.context['form']['jcr_email'].value(), ('', None))
        form = self.form_class(data=self.data(jcr_email=''))
        self.assertFalse(form.is_valid())
        self.assertIn('jcr_email', form.errors)
        self.assertTemplateUsed(response, f'{self.template_prefix}{self.kind}_form.html')
        self.assertTemplateUsed(response, f'{self.template_prefix}base.html')

    def test_post_without_csrf_cannot_create_or_delete(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.admin_user)
        self.assertEqual(client.post(reverse(f'{self.kind}_create'), self.data()).status_code, 403)
        record = self.model.objects.create(**self.data())
        self.assertEqual(client.post(reverse(f'{self.kind}_delete', args=[record.pk])).status_code, 403)
        self.assertTrue(self.model.objects.filter(pk=record.pk).exists())

    def test_missing_records_return_404(self):
        for operation in ('detail', 'update', 'delete'):
            self.assertEqual(self.client.get(reverse(f'{self.kind}_{operation}', args=[99999])).status_code, 404)

    def test_normalizes_values(self):
        data = self.data(jcr_name='  Sample   Person  ', jcr_email='PERSON@EXAMPLE.COM')
        data[self.id_field] = data[self.id_field].lower()
        data.update(jcr_first_name='  Sample  ', jcr_middle_name='', jcr_last_name=' Person  ')
        form = self.form_class(data=data)
        self.assertTrue(form.is_valid(), form.errors)
        record = form.save()
        self.assertEqual(record.full_name, 'Sample Person')
        self.assertEqual(record.jcr_email, 'person@example.com')
        if self.kind == 'teacher':
            self.assertEqual(getattr(record, self.id_field), data[self.id_field].upper())
        else:
            self.assertRegex(record.jcr_student_id, r'^\d{2}-SC-\d{4,}$')

    def test_concurrent_duplicate_does_not_crash(self):
        with patch.object(self.form_class, 'save', side_effect=IntegrityError('duplicate')):
            response = self.client.post(reverse(f'{self.kind}_create'), self.data())
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'was just registered')
        self.assertEqual(self.model.objects.count(), 0)


class JCRStudentCrudTests(JCRCrudMixin, TestCase):
    model = Students
    form_class = StudentForm
    kind = 'student'
    id_field = 'jcr_student_id'
    data = staticmethod(jcr_student_data)

    def test_only_year_levels_1_through_4(self):
        for year in (0, 5, -1, 'abc', '1.5', ''):
            with self.subTest(year=year):
                form = StudentForm(data=self.data(jcr_year_level=year))
                self.assertFalse(form.is_valid())
                self.assertIn('jcr_year_level', form.errors)
        for year in range(1, 5):
            form = StudentForm(data=self.data(jcr_year_level=year))
            self.assertTrue(form.is_valid(), form.errors)

    def test_email_cannot_be_shared_with_teacher(self):
        Teachers.objects.create(**jcr_teacher_data())
        form = StudentForm(data=self.data(jcr_email='TEACHER1@EXAMPLE.COM'))
        self.assertFalse(form.is_valid())
        self.assertIn('jcr_email', form.errors)

    def test_database_enforces_year_and_case_insensitive_uniqueness(self):
        first = Students.objects.create(**self.data())
        for changes in (
            {'jcr_student_id': first.jcr_student_id.lower()}, {'jcr_email': 'STUDENT1@EXAMPLE.COM'},
            {'jcr_year_level': 5}, {'jcr_year_level': 0}, {'jcr_age': 121},
        ):
            with self.subTest(changes=changes):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    record = Students.objects.create(**self.data(2))
                    Students.objects.filter(pk=record.pk).update(**changes)


class JCRTeacherCrudTests(JCRCrudMixin, TestCase):
    template_prefix = 'teacher/'
    model = Teachers
    form_class = TeacherForm
    kind = 'teacher'
    id_field = 'jcr_teacher_id'
    data = staticmethod(jcr_teacher_data)

    def test_email_cannot_be_shared_with_student(self):
        Students.objects.create(**jcr_student_data())
        form = TeacherForm(data=self.data(jcr_email='STUDENT1@EXAMPLE.COM'))
        self.assertFalse(form.is_valid())
        self.assertIn('jcr_email', form.errors)

    def test_database_enforces_unique_teacher_id_and_email(self):
        Teachers.objects.create(**self.data())
        for changes in ({'jcr_teacher_id': 't-sc-0001'}, {'jcr_email': 'TEACHER1@EXAMPLE.COM'}):
            with self.subTest(changes=changes):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    record = Teachers.objects.create(**self.data(2))
                    Teachers.objects.filter(pk=record.pk).update(**changes)


class JCRDirectoryTests(TestCase):
    def setUp(self):
        self.client.force_login(get_user_model().objects.create_user(username='directoryadmin', is_staff=True))

    @classmethod
    def setUpTestData(cls):
        Students.objects.bulk_create([
            Students(**jcr_student_data(i, jcr_course='BSIT' if i <= 11 else 'BSA', jcr_year_level=2 if i <= 11 else 4))
            for i in range(1, 14)
        ])
        Teachers.objects.bulk_create([
            Teachers(**jcr_teacher_data(
                i,
                jcr_department='IT' if i <= 11 else 'Business',
                jcr_address='Quezon City' if i <= 11 else 'Makati City',
            ))
            for i in range(1, 14)
        ])

    def test_both_directories_have_ten_records_per_page(self):
        for kind in ('student', 'teacher'):
            with self.subTest(kind=kind):
                first = self.client.get(reverse(f'{kind}_list'))
                second = self.client.get(reverse(f'{kind}_list'), {'page': 2})
                self.assertEqual(len(first.context['page_obj']), 10)
                self.assertEqual(len(second.context['page_obj']), 3)
                first_ids = {record.pk for record in first.context['page_obj']}
                second_ids = {record.pk for record in second.context['page_obj']}
                self.assertFalse(first_ids & second_ids)
                self.assertEqual(first.context['page_obj'].paginator.count, 13)

    def test_student_combined_filters_and_pagination_keep_query(self):
        response = self.client.get(reverse('student_list'), {'q': 'Sample', 'course': 'BSIT', 'year_level': 2})
        self.assertEqual(response.context['page_obj'].paginator.count, 11)
        self.assertEqual(len(response.context['page_obj']), 10)
        self.assertContains(response, 'q=Sample&amp;course=BSIT&amp;year_level=2&amp;page=2')
        response = self.client.get(reverse('student_list'), {'q': 'Sample', 'course': 'BSIT', 'year_level': 2, 'page': 2})
        self.assertEqual(len(response.context['page_obj']), 1)

    def test_teacher_combined_filters_and_pagination_keep_query(self):
        response = self.client.get(reverse('teacher_list'), {'q': 'Sample', 'department': 'IT'})
        self.assertEqual(response.context['page_obj'].paginator.count, 11)
        self.assertContains(response, 'department=IT&amp;page=2')
        self.assertNotContains(response, '>Subject</th>')
        self.assertContains(response, '>Address</th>')
        response = self.client.get(reverse('teacher_list'), {'q': 'Sample', 'department': 'IT', 'page': 2})
        self.assertEqual(len(response.context['page_obj']), 1)

    def test_search_by_id_name_and_email(self):
        for kind, query in (('student', 'STU-0013'), ('teacher', 'T-SC-0013'), ('student', 'student13@example.com'), ('teacher', 'teacher13@example.com'), ('student', 'Student 13'), ('teacher', 'Teacher 13')):
            with self.subTest(kind=kind, query=query):
                response = self.client.get(reverse(f'{kind}_list'), {'q': query})
                self.assertEqual(response.context['page_obj'].paginator.count, 1)

    def test_invalid_page_parameters_do_not_crash(self):
        for kind in ('student', 'teacher'):
            for page in ('abc', 0, -1, 999):
                response = self.client.get(reverse(f'{kind}_list'), {'page': page})
                self.assertEqual(response.status_code, 200)
                self.assertLessEqual(len(response.context['page_obj']), 10)

    def test_empty_filters_and_invalid_year(self):
        for kind in ('student', 'teacher'):
            response = self.client.get(reverse(f'{kind}_list'), {'q': 'no-matching-record'})
            self.assertContains(response, f'No {kind} records found.')
            self.assertEqual(len(response.context['page_obj']), 0)
        response = self.client.get(reverse('student_list'), {'year_level': 'invalid'})
        self.assertEqual(len(response.context['page_obj']), 0)

    def test_student_column_order_matches_requirement(self):
        response = self.client.get(reverse('student_list'))
        html = response.content.decode()
        positions = [html.index(f'>{label}</th>') for label in ('ID', 'Student ID', 'Full Name', 'Age', 'Email', 'Year Level', 'Course', 'Address', 'Actions')]
        self.assertEqual(positions, sorted(positions))

    def test_navigation_header_and_footer_on_all_main_pages(self):
        for page in ('home', 'student_list', 'teacher_list', 'about'):
            response = self.client.get(reverse(page))
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, 'aria-label="Main navigation"')
            self.assertContains(response, 'id="sidebar"')
            self.assertContains(response, '<header class="topbar">')
            self.assertContains(response, '<footer class="site-footer">')
            for target in ('home', 'student_list', 'teacher_list', 'about'):
                self.assertContains(response, f'href="{reverse(target)}"')

    def test_dashboard_statistics_use_database_counts(self):
        response = self.client.get(reverse('home'))
        self.assertEqual(response.context['student_count'], 13)
        self.assertEqual(response.context['teacher_count'], 13)
        self.assertEqual(response.context['course_count'], 2)
        self.assertEqual(len(response.context['recent_students']), 5)
        self.assertEqual([year['total'] for year in response.context['year_counts']], [0, 11, 0, 2])

    def test_teacher_seed_uses_names_and_is_idempotent(self):
        output = StringIO()
        call_command('seed_teachers', email_domain='email.com', stdout=output)
        count = Teachers.objects.count()
        call_command('seed_teachers', email_domain='email.com', stdout=output)
        self.assertEqual(Teachers.objects.count(), count)
        maria = Teachers.objects.get(jcr_first_name='Maria', jcr_last_name='Santos')
        self.assertEqual(maria.jcr_email, 'mariasantos@email.com')
        self.assertRegex(maria.jcr_teacher_id, r'^T-SC-[0-9]{4,}$')
        self.assertFalse(Teachers.objects.filter(jcr_teacher_id__startswith='DEMO-').exists())


def legacy_student_data(index=1, **changes):
    return {**jcr_student_data(index), 'jcr_name': f'Sample Student {index}', **changes}


class JCRStudentTeacherMigrationTests(TransactionTestCase):
    def test_legacy_student_ids_continue_after_existing_and_reserved_numbers(self):
        before = [('students', '0006_email_names_without_dots')]
        after = [('students', '0007_legacy_student_ids')]
        executor = MigrationExecutor(connection)
        try:
            executor.migrate(before)
            apps = executor.loader.project_state(before).apps
            Student = apps.get_model('students', 'Students')
            Sequence = apps.get_model('students', 'StudentIDSequence')
            User = apps.get_model('auth', 'User')
            user = User.objects.create(username='legacyidstudent')
            first = Student.objects.create(**legacy_student_data(1, jcr_user=user))
            second = Student.objects.create(**legacy_student_data(2))
            existing = Student.objects.create(**legacy_student_data(3, jcr_student_id='26-SC-0009'))
            other_year = Student.objects.create(**legacy_student_data(4, jcr_student_id='25-SC-0001'))
            # Reserve numbers from records that may already have been deleted.
            Sequence.objects.update_or_create(jcr_prefix='26-SC', defaults={'jcr_last_number': 12})
            fields = [field.name for field in Student._meta.concrete_fields if field.name != 'jcr_student_id']
            original_records = list(Student.objects.order_by('pk').values(*fields))
            MigrationExecutor(connection).migrate(after)
            first.refresh_from_db()
            second.refresh_from_db()
            existing.refresh_from_db()
            other_year.refresh_from_db()
            self.assertEqual(first.jcr_student_id, '26-SC-0013')
            self.assertEqual(second.jcr_student_id, '26-SC-0014')
            self.assertEqual(existing.jcr_student_id, '26-SC-0009')
            self.assertEqual(other_year.jcr_student_id, '25-SC-0001')
            self.assertEqual(list(Student.objects.order_by('pk').values(*fields)), original_records)
            data = legacy_student_data(5)
            data.pop('jcr_student_id')
            executor = MigrationExecutor(connection)
            executor.migrate(executor.loader.graph.leaf_nodes())
            from datetime import date
            with patch('students.models.timezone.localdate', return_value=date(2026, 12, 2)):
                self.assertEqual(Students.objects.create(**{key: value for key, value in data.items() if key != 'jcr_name'}).jcr_student_id, '26-SC-0005')
        finally:
            executor = MigrationExecutor(connection)
            executor.migrate(executor.loader.graph.leaf_nodes())

    def test_legacy_student_ids_skip_existing_numbers_without_a_counter(self):
        before = [('students', '0006_email_names_without_dots')]
        after = [('students', '0007_legacy_student_ids')]
        executor = MigrationExecutor(connection)
        try:
            executor.migrate(before)
            apps = executor.loader.project_state(before).apps
            Student = apps.get_model('students', 'Students')
            Sequence = apps.get_model('students', 'StudentIDSequence')
            first = Student.objects.create(**legacy_student_data(1))
            second = Student.objects.create(**legacy_student_data(2))
            third = Student.objects.create(**legacy_student_data(3, jcr_student_id='26-SC-0003'))
            MigrationExecutor(connection).migrate(after)
            first.refresh_from_db()
            second.refresh_from_db()
            third.refresh_from_db()
            self.assertEqual(first.jcr_student_id, '26-SC-0004')
            self.assertEqual(second.jcr_student_id, '26-SC-0005')
            self.assertEqual(third.jcr_student_id, '26-SC-0003')
            self.assertEqual(Sequence.objects.get(pk='26-SC').jcr_last_number, 5)
        finally:
            executor = MigrationExecutor(connection)
            executor.migrate(executor.loader.graph.leaf_nodes())

    def test_email_dots_removed_with_collisions_and_account_links_preserved(self):
        before = [('students', '0005_teacher_ids_named_emails')]
        after = [('students', '0006_email_names_without_dots')]
        executor = MigrationExecutor(connection)
        try:
            executor.migrate(before)
            apps = executor.loader.project_state(before).apps
            Student = apps.get_model('students', 'Students')
            Teacher = apps.get_model('students', 'Teachers')
            User = apps.get_model('auth', 'User')
            user = User.objects.create(username='nodotteacher', email='ma.ria.santos@email.com')
            student = Student.objects.create(
                jcr_student_id='26-SC-0001', jcr_name='Maria Santos',
                jcr_email='maria.santos@email.com', jcr_course='BSIT',
            )
            unrelated = Student.objects.create(
                jcr_student_id='26-SC-0002', jcr_name='Other Person',
                jcr_email='other.person@school.edu', jcr_course='BSIT',
            )
            Teacher.objects.create(
                jcr_teacher_id='T-SC-0001', jcr_name='Maria Santos', jcr_age=35,
                jcr_email='mariasantos@email.com', jcr_department='IT', jcr_subject='Web',
            )
            teacher = Teacher.objects.create(
                jcr_teacher_id='T-SC-0002', jcr_name='Maria Santos', jcr_age=35,
                jcr_email=user.email, jcr_department='IT', jcr_subject='Web', jcr_user=user,
            )
            MigrationExecutor(connection).migrate(after)
            student.refresh_from_db()
            teacher.refresh_from_db()
            unrelated.refresh_from_db()
            user.refresh_from_db()
            self.assertEqual(student.jcr_email, 'mariasantos2@email.com')
            self.assertEqual(teacher.jcr_email, 'mariasantos3@email.com')
            self.assertEqual(user.email, teacher.jcr_email)
            self.assertEqual(teacher.jcr_user_id, user.pk)
            self.assertEqual(teacher.jcr_teacher_id, 'T-SC-0002')
            self.assertEqual(student.jcr_student_id, '26-SC-0001')
            self.assertEqual(unrelated.jcr_email, 'other.person@school.edu')
        finally:
            executor = MigrationExecutor(connection)
            executor.migrate(executor.loader.graph.leaf_nodes())

    def test_migration_preserves_existing_students(self):
        before = [('students', '0002_student_jcr_email')]
        after = [('students', '0004_student_names_accounts')]
        executor = MigrationExecutor(connection)
        try:
            executor.migrate(before)
            LegacyStudent = executor.loader.project_state(before).apps.get_model('students', 'Students')
            for index in range(1, 3):
                LegacyStudent.objects.create(jcr_name=f'Legacy Student {index}', jcr_age=20, jcr_course='BSIT', jcr_email=f'legacy{index}@example.com')
            records = list(LegacyStudent.objects.order_by('id').values_list('id', 'jcr_name', 'jcr_age', 'jcr_course', 'jcr_email'))
            executor = MigrationExecutor(connection)
            executor.migrate(after)
            StudentAfter = executor.loader.project_state(after).apps.get_model('students', 'Students')
            self.assertEqual(list(StudentAfter.objects.order_by('id').values_list('id', 'jcr_name', 'jcr_age', 'jcr_course', 'jcr_email')), records)
            self.assertEqual(StudentAfter.objects.count(), 2)
            self.assertEqual(len(set(StudentAfter.objects.values_list('jcr_student_id', flat=True))), 2)
            self.assertTrue(all(student.jcr_year_level == 1 for student in StudentAfter.objects.all()))
        finally:
            executor = MigrationExecutor(connection)
            executor.migrate(executor.loader.graph.leaf_nodes())

    def test_directory_migration_preserves_accounts_and_real_emails(self):
        before = [('students', '0004_student_names_accounts')]
        after = [('students', '0005_teacher_ids_named_emails')]
        executor = MigrationExecutor(connection)
        try:
            executor.migrate(before)
            apps = executor.loader.project_state(before).apps
            Student = apps.get_model('students', 'Students')
            Teacher = apps.get_model('students', 'Teachers')
            User = apps.get_model('auth', 'User')
            user = User.objects.create(username='migrationteacher', email='demo.teacher01@example.com')
            student = Student.objects.create(
                jcr_student_id='26-SC-0021', jcr_name='Maria Santos', jcr_first_name='Maria',
                jcr_last_name='Santos', jcr_age=20, jcr_course='BSIT', jcr_email='student-1@example.com',
            )
            teacher = Teacher.objects.create(
                jcr_teacher_id='DEMO-T-001', jcr_name='Maria Santos', jcr_age=35,
                jcr_email=user.email, jcr_department='IT', jcr_subject='Programming', jcr_user=user,
            )
            preserved = Teacher.objects.create(
                jcr_teacher_id='T-SC-0042', jcr_name='Existing Teacher', jcr_age=35,
                jcr_email='maria.santos@email.com', jcr_department='IT', jcr_subject='Programming',
            )
            executor = MigrationExecutor(connection)
            executor.migrate(after)
            migrated_student = Student.objects.get(pk=student.pk)
            migrated_teacher = Teacher.objects.get(pk=teacher.pk)
            self.assertEqual(migrated_student.jcr_email, 'maria.santos.2@email.com')
            self.assertEqual(migrated_student.jcr_student_id, '26-SC-0021')
            self.assertEqual(migrated_teacher.jcr_email, 'maria.santos.3@email.com')
            self.assertEqual(migrated_teacher.jcr_teacher_id, 'T-SC-0043')
            self.assertEqual(migrated_teacher.jcr_user_id, user.pk)
            user.refresh_from_db()
            self.assertEqual(user.email, migrated_teacher.jcr_email)
            kept = Teacher.objects.get(pk=preserved.pk)
            self.assertEqual(kept.jcr_teacher_id, 'T-SC-0042')
            self.assertEqual(kept.jcr_email, 'maria.santos@email.com')
            executor = MigrationExecutor(connection)
            executor.migrate(executor.loader.graph.leaf_nodes())
            new_data = jcr_teacher_data(99, jcr_email='next.teacher@email.com')
            new_data.pop('jcr_teacher_id')
            self.assertEqual(Teachers.objects.create(**new_data).jcr_teacher_id, 'T-SC-0003')
        finally:
            executor = MigrationExecutor(connection)
            executor.migrate(executor.loader.graph.leaf_nodes())


class JCRViewRefactorTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        from .access import link_account

        User = get_user_model()
        cls.admin = User.objects.create_user('viewadmin', is_staff=True)
        cls.student_user = User.objects.create_user('viewstudent')
        cls.teacher_user = User.objects.create_user('viewteacher')
        cls.student = Students.objects.create(**jcr_student_data())
        cls.teacher = Teachers.objects.create(**jcr_teacher_data())
        link_account(cls.student, cls.student_user)
        link_account(cls.teacher, cls.teacher_user)

    def test_method_checks_preserve_role_permissions(self):
        self.client.force_login(self.admin)
        for route in ('home', 'about', 'student_list', 'teacher_list', 'course_list', 'subject_list', 'account_list'):
            with self.subTest(route=route):
                self.assertEqual(self.client.post(reverse(route), {}).status_code, 405)
                self.assertEqual(self.client.head(reverse(route)).status_code, 200)
        for route in ('student_create', 'teacher_create', 'course_create', 'subject_create', 'account_create'):
            self.assertEqual(self.client.put(reverse(route), '{}', content_type='application/json').status_code, 405)
        for user in (self.student_user, self.teacher_user):
            self.client.force_login(user)
            for route in ('teacher_list', 'teacher_create', 'course_create', 'subject_create', 'account_create'):
                self.assertEqual(self.client.get(reverse(route)).status_code, 403)
                self.assertEqual(self.client.post(reverse(route), {}).status_code, 403)
        self.assertEqual(self.client.post(reverse('student_create'), {}).status_code, 200)
        self.assertEqual(self.client.post(reverse('student_delete', args=[self.student.pk])).status_code, 403)
        self.client.force_login(self.student_user)
        self.assertEqual(self.client.get(reverse('student_detail', args=[self.student.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse('student_create')).status_code, 403)

    def test_course_and_subject_routes_keep_their_templates_and_validation(self):
        self.client.force_login(self.admin)
        for kind, template, data in (
            ('course', 'students/course_form.html', {'jcr_code': 'TEST', 'jcr_name': 'Test course'}),
            ('subject', 'students/home.html', {'jcr_name': 'Test subject'}),
        ):
            with self.subTest(kind=kind):
                response = self.client.get(reverse(f'{kind}_create'))
                self.assertTemplateUsed(response, template)
                response = self.client.post(reverse(f'{kind}_create'), {})
                self.assertContains(response, 'This field is required.')
                response = self.client.post(reverse(f'{kind}_create'), data)
                self.assertRedirects(response, reverse(f'{kind}_list'))
                response = self.client.get(reverse(f'{kind}_list'))
                self.assertContains(response, data['jcr_name'])

    def test_account_profiles_load_in_batches_and_keep_the_first_valid_link(self):
        from .access import link_account, populate_account_records

        users = [self.student_user, self.teacher_user]
        for index in range(2, 7):
            user = get_user_model().objects.create_user(f'viewstudent{index}')
            record = Students.objects.create(**jcr_student_data(index))
            link_account(record, user)
            users.append(user)
        link_account(Students.objects.order_by('-pk').first(), self.student_user)
        for subset in (users[:2], users):
            accounts = get_user_model().objects.filter(pk__in=[user.pk for user in subset]).prefetch_related('groups')
            with self.assertNumQueries(4):
                populate_account_records(accounts)
            accounts = {user.pk: user for user in accounts}
            self.assertEqual(accounts[self.student_user.pk].jcr_student.pk, self.student.pk)
            self.assertEqual(accounts[self.teacher_user.pk].jcr_teacher.pk, self.teacher.pk)
            self.assertIsNone(accounts[self.student_user.pk].jcr_teacher)
        self.client.force_login(self.admin)
        response = self.client.get(reverse('account_list'))
        self.assertContains(response, self.student.jcr_student_id)
        self.assertContains(response, self.teacher.jcr_teacher_id)

    def test_account_creation_links_students_and_teachers_and_hashes_passwords(self):
        from .access import record_account

        self.client.force_login(self.admin)
        password = 'Campus!Record!Pass9084'
        for role, model, data in (('student', Students, jcr_student_data), ('teacher', Teachers, jcr_teacher_data)):
            with self.subTest(role=role):
                record = model.objects.create(**data(2))
                response = self.client.post(reverse('account_create'), {
                    'username': f'new-{role}', 'role': role, role: record.pk,
                    'password1': password, 'password2': password,
                })
                self.assertRedirects(response, reverse('account_list'))
                user = record_account(record)
                self.assertEqual(user.email, record.jcr_email)
                self.assertTrue(user.check_password(password))
                self.assertFalse(user.is_staff)

    def test_account_save_rechecks_links_before_creating_a_user(self):
        from .access import link_account, record_account
        from .forms import AccountCreationForm

        record = Students.objects.create(**jcr_student_data(2))
        form = AccountCreationForm(data={
            'username': 'already-linked', 'role': 'student', 'student': record.pk,
            'password1': 'Campus!Record!Pass9084', 'password2': 'Campus!Record!Pass9084',
        })
        self.assertTrue(form.is_valid(), form.errors)
        link_account(record, self.student_user)
        self.assertIsNone(form.save())
        self.assertIn('student', form.errors)
        self.assertEqual(record_account(record).pk, self.student_user.pk)
        self.assertFalse(get_user_model().objects.filter(username='already-linked').exists())

    def test_account_save_without_commit_does_not_write_or_link_a_user(self):
        from .access import record_account
        from .forms import AccountCreationForm

        record = Students.objects.create(**jcr_student_data(2))
        form = AccountCreationForm(data={
            'username': 'uncommitted', 'role': 'student', 'student': record.pk,
            'password1': 'Campus!Record!Pass9084', 'password2': 'Campus!Record!Pass9084',
        })
        self.assertTrue(form.is_valid(), form.errors)
        user = form.save(commit=False)
        self.assertIsNone(user.pk)
        self.assertTrue(user.check_password('Campus!Record!Pass9084'))
        self.assertIsNone(record_account(record))
        self.assertFalse(get_user_model().objects.filter(username='uncommitted').exists())


class JCRTeacherAppMigrationTests(TransactionTestCase):
    def test_move_preserves_records_counters_accounts_permissions_and_history(self):
        from django.contrib.admin.models import CHANGE, LogEntry
        from django.contrib.auth.models import Group, Permission
        from django.contrib.contenttypes.models import ContentType

        from teacher.models import TeacherIDSequence

        from .access import account_record

        before = [('teacher', None), ('students', '0014_students_jcr_phone')]
        after = [('teacher', '0001_initial')]
        try:
            MigrationExecutor(connection).migrate(before)
            old_apps = MigrationExecutor(connection).loader.project_state([
                ('students', '0014_students_jcr_phone'),
            ]).apps
            OldTeacher = old_apps.get_model('students', 'Teachers')
            OldSequence = old_apps.get_model('students', 'TeacherIDSequence')
            record = OldTeacher.objects.create(**jcr_teacher_data())
            original = OldTeacher.objects.values().get(pk=record.pk)
            OldSequence.objects.update_or_create(jcr_prefix='T-SC', defaults={'jcr_last_number': 8})
            user = get_user_model().objects.create_user('teacherappmigration')
            group = Group.objects.create(name=f'sis:teacher:{record.pk}')
            group.user_set.add(user)
            content_type, _ = ContentType.objects.get_or_create(app_label='students', model='teachers')
            permission, _ = Permission.objects.get_or_create(
                content_type=content_type, codename='change_teachers', defaults={'name': 'Can change teacher'},
            )
            user.user_permissions.add(permission)
            group.permissions.add(permission)
            log = LogEntry.objects.create(
                user=user, content_type=content_type, object_id=str(record.pk),
                object_repr='Sample Teacher 1', action_flag=CHANGE,
            )
            tables = set(connection.introspection.table_names())

            executor = MigrationExecutor(connection)
            executor.migrate(after)
            state = executor.loader.project_state(after).apps
            self.assertEqual(state.get_model('teacher', 'Teachers')._meta.db_table, 'teachers')
            with self.assertRaises(LookupError):
                state.get_model('students', 'Teachers')
            self.assertEqual(set(connection.introspection.table_names()), tables)
            self.assertEqual(Teachers.objects.values().get(pk=record.pk), original)
            self.assertEqual(TeacherIDSequence.objects.get(pk='T-SC').jcr_last_number, 8)
            self.assertEqual(account_record(user, 'teacher').pk, record.pk)
            content_type.refresh_from_db()
            self.assertEqual(content_type.app_label, 'teacher')
            self.assertEqual(log.content_type_id, content_type.pk)
            self.assertTrue(user.user_permissions.filter(pk=permission.pk).exists())
            self.assertTrue(group.permissions.filter(pk=permission.pk).exists())
            following = Teachers.objects.create(**jcr_teacher_data(2))
            self.assertEqual(following.jcr_teacher_id, 'T-SC-0009')

            MigrationExecutor(connection).migrate(before)
            self.assertEqual(OldTeacher.objects.values().get(pk=record.pk), original)
            self.assertTrue(OldTeacher.objects.filter(pk=following.pk).exists())
            self.assertEqual(OldSequence.objects.get(pk='T-SC').jcr_last_number, 9)
            content_type.refresh_from_db()
            self.assertEqual(content_type.app_label, 'students')
            self.assertEqual(LogEntry.objects.get(pk=log.pk).content_type_id, content_type.pk)
            self.assertTrue(group.user_set.filter(pk=user.pk).exists())
        finally:
            executor = MigrationExecutor(connection)
            executor.migrate(executor.loader.graph.leaf_nodes())
