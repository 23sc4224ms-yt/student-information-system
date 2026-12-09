from django import forms
from django.contrib.auth import get_user_model
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import Client, TestCase, TransactionTestCase
from django.urls import reverse

from teacher.forms import TeacherForm

from .accounts import link_account, record_account
from .forms import StudentForm
from .models import Course, Students, Subject, Teachers
from .tests import jcr_student_data, jcr_teacher_data


class JCRCatalogTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.admin = User.objects.create_user('catalogadmin', is_staff=True, is_superuser=True)
        cls.student_user = User.objects.create_user('catalogstudent')
        cls.teacher_user = User.objects.create_user('catalogteacher')
        cls.student = Students.objects.create(**jcr_student_data())
        link_account(cls.student, cls.student_user)
        cls.teacher = Teachers.objects.create(**jcr_teacher_data())
        link_account(cls.teacher, cls.teacher_user)
        Subject.objects.get_or_create(jcr_name='Web Development')

    def setUp(self):
        self.client.force_login(self.admin)

    def test_added_course_is_selectable_when_creating_a_student(self):
        response = self.client.post(reverse('course_create'), {
            'jcr_code': ' bsed ', 'jcr_name': 'Bachelor of Secondary Education',
        })
        self.assertRedirects(response, reverse('course_list'))
        self.assertEqual(Course.objects.get(jcr_code='BSED').jcr_name, 'Bachelor of Secondary Education')
        self.assertIn('BSED', dict(StudentForm().fields['jcr_course'].choices))
        response = self.client.post(reverse('student_create'), jcr_student_data(2, jcr_course='BSED'))
        self.assertRedirects(response, reverse('student_list'))
        self.assertEqual(Students.objects.get(jcr_email='student2@example.com').jcr_course, 'BSED')

    def test_teacher_form_uses_subject_input_and_address_without_add_subject(self):
        teacher_form = TeacherForm()
        self.assertNotIn('jcr_subject', teacher_form.fields)
        self.assertIn('jcr_address', teacher_form.fields)
        form_page = self.client.get(reverse('teacher_create'))
        self.assertNotContains(form_page, 'Add subject')
        self.assertNotContains(form_page, 'Select a subject')
        response = self.client.post(reverse('teacher_create'), jcr_teacher_data(
            2, jcr_first_name='  Maria ', jcr_middle_name=' Ana ', jcr_last_name=' Santos ',
            jcr_subject='  Data   Science ', jcr_address='456 Campus Ave, Manila', jcr_name='Ignored Full Name',
        ))
        self.assertRedirects(response, reverse('teacher_list'))
        teacher = Teachers.objects.get(jcr_email='teacher2@example.com')
        self.assertEqual(teacher.full_name, 'Maria Ana Santos')
        self.assertEqual(teacher.jcr_address, '456 Campus Ave, Manila')
        self.assertEqual((teacher.jcr_first_name, teacher.jcr_middle_name, teacher.jcr_last_name), ('Maria', 'Ana', 'Santos'))
        response = self.client.get(reverse('teacher_list'))
        self.assertTemplateUsed(response, 'teacher/teacher_list.html')
        self.assertContains(response, 'Full Name</th>')
        self.assertContains(response, '>Maria Ana Santos</a>')
        self.assertNotContains(response, 'First Name</th>')
        self.assertNotContains(response, 'Middle Name</th>')
        self.assertNotContains(response, 'Last Name</th>')
        detail = self.client.get(reverse('teacher_detail', args=[teacher.pk]))
        self.assertTemplateUsed(detail, 'teacher/teacher_detail.html')
        self.assertContains(detail, '456 Campus Ave, Manila')
        self.assertNotContains(detail, '<dt>Subject</dt>')
        self.assertNotContains(detail, 'Data Science')

    def test_teacher_names_required_except_middle_and_edit_keeps_id(self):
        for field in ('jcr_first_name', 'jcr_last_name'):
            for value in ('', '12345'):
                with self.subTest(field=field, value=value):
                    form = TeacherForm(data=jcr_teacher_data(2, **{field: value}))
                    self.assertFalse(form.is_valid())
                    self.assertIn(field, form.errors)
        form = TeacherForm(data=jcr_teacher_data(
            jcr_first_name='Juan', jcr_middle_name='', jcr_last_name='Reyes',
        ), instance=self.teacher)
        self.assertTrue(form.is_valid(), form.errors)
        saved = form.save()
        self.assertEqual(saved.full_name, 'Juan Reyes')
        self.assertEqual(saved.jcr_teacher_id, 'T-SC-0001')

    def test_new_records_reject_unregistered_courses_and_blank_teacher_fields(self):
        for form in (
            StudentForm(data=jcr_student_data(2, jcr_course='UNREGISTERED')),
            TeacherForm(data=jcr_teacher_data(2, jcr_address='   ')),
        ):
            self.assertFalse(form.is_valid())
        self.assertEqual(Students.objects.count(), 1)
        self.assertEqual(Teachers.objects.count(), 1)

    def test_duplicate_catalog_names_are_case_insensitive(self):
        response = self.client.post(reverse('course_create'), {'jcr_code': 'bsit'})
        self.assertContains(response, 'This course code is already registered.')
        response = self.client.post(reverse('subject_create'), {'jcr_name': 'web development'})
        self.assertContains(response, 'This subject is already registered.')
        self.assertEqual(Subject.objects.filter(jcr_name__iexact='Web Development').count(), 1)

    def test_catalog_management_is_admin_only_and_requires_csrf(self):
        for user in (self.student_user, self.teacher_user):
            self.client.force_login(user)
            for kind in ('course', 'subject'):
                self.assertEqual(self.client.get(reverse(f'{kind}_list')).status_code, 403)
                self.assertEqual(self.client.get(reverse(f'{kind}_create')).status_code, 403)
                self.assertEqual(self.client.post(reverse(f'{kind}_create'), {}).status_code, 403)
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.admin)
        for kind in ('course', 'subject'):
            self.assertEqual(client.post(reverse(f'{kind}_create'), {}).status_code, 403)

    def test_admin_catalog_renames_update_existing_record_selections(self):
        course = Course.objects.get(jcr_code='BSIT')
        response = self.client.post(reverse('admin:students_course_change', args=[course.pk]), {
            'jcr_code': 'BSIT-NEW', 'jcr_name': 'Information Technology', '_save': 'Save',
        })
        self.assertEqual(response.status_code, 302)
        self.student.refresh_from_db()
        self.assertEqual(self.student.jcr_course, 'BSIT-NEW')


class JCRTeacherNameMigrationTests(TransactionTestCase):
    def test_teacher_names_and_existing_catalog_values_are_preserved(self):
        before = [('students', '0007_legacy_student_ids')]
        after = [('students', '0008_teacher_names_courses_subjects')]
        executor = MigrationExecutor(connection)
        try:
            executor.migrate(before)
            apps = executor.loader.project_state(before).apps
            Teacher = apps.get_model('students', 'Teachers')
            Student = apps.get_model('students', 'Students')
            User = apps.get_model('auth', 'User')
            user = User.objects.create(username='preservedteacher')
            teacher = Teacher.objects.create(
                jcr_teacher_id='T-SC-0042', jcr_name='Camille Dela Cruz', jcr_age=35,
                jcr_email='camilledelacruz@email.com', jcr_department='IT',
                jcr_subject='Existing Subject', jcr_user=user,
            )
            Student.objects.create(**jcr_student_data(jcr_course='CUSTOM'))
            fields = [field.name for field in Teacher._meta.concrete_fields]
            original = list(Teacher.objects.values(*fields))
            executor = MigrationExecutor(connection)
            executor.migrate(after)
            apps_after = executor.loader.project_state(after).apps
            TeacherAfter = apps_after.get_model('students', 'Teachers')
            SubjectAfter = apps_after.get_model('students', 'Subject')
            CourseAfter = apps_after.get_model('students', 'Course')
            self.assertEqual(list(TeacherAfter.objects.values(*fields)), original)
            record = TeacherAfter.objects.get(pk=teacher.pk)
            self.assertEqual(record.jcr_first_name, 'Camille Dela')
            self.assertEqual(record.jcr_middle_name, '')
            self.assertEqual(record.jcr_last_name, 'Cruz')
            self.assertTrue(SubjectAfter.objects.filter(jcr_name='Existing Subject').exists())
            self.assertTrue(CourseAfter.objects.filter(jcr_code='CUSTOM').exists())
        finally:
            executor = MigrationExecutor(connection)
            executor.migrate(executor.loader.graph.leaf_nodes())

    def test_teacher_address_migration_preserves_existing_teachers(self):
        before = [('students', '0008_teacher_names_courses_subjects')]
        after = [('students', '0009_teacher_address')]
        executor = MigrationExecutor(connection)
        try:
            executor.migrate(before)
            apps = executor.loader.project_state(before).apps
            Teacher = apps.get_model('students', 'Teachers')
            teacher = Teacher.objects.create(
                jcr_teacher_id='T-SC-0099', jcr_first_name='Elena', jcr_last_name='Navarro',
                jcr_name='Elena Navarro', jcr_age=39, jcr_email='elenanavarro@email.com',
                jcr_department='General Education', jcr_subject='Communication',
            )
            MigrationExecutor(connection).migrate(after)
            apps_after = MigrationExecutor(connection).loader.project_state(after).apps
            TeacherAfter = apps_after.get_model('students', 'Teachers')
            migrated = TeacherAfter.objects.get(pk=teacher.pk)
            self.assertEqual(migrated.jcr_name, 'Elena Navarro')
            self.assertEqual(migrated.jcr_department, 'General Education')
            self.assertEqual(migrated.jcr_address, '')
        finally:
            executor = MigrationExecutor(connection)
            executor.migrate(executor.loader.graph.leaf_nodes())

    def test_teacher_subject_migration_preserves_existing_teachers(self):
        before = [('students', '0009_teacher_address')]
        after = [('students', '0010_teacher_subject')]
        executor = MigrationExecutor(connection)
        try:
            executor.migrate(before)
            apps = executor.loader.project_state(before).apps
            Teacher = apps.get_model('students', 'Teachers')
            teacher = Teacher.objects.create(
                jcr_teacher_id='T-SC-0100', jcr_first_name='Paolo', jcr_last_name='Garcia',
                jcr_name='Paolo Garcia', jcr_age=38, jcr_email='paologarcia@email.com',
                jcr_department='Information Technology', jcr_address='Taguig City',
            )
            MigrationExecutor(connection).migrate(after)
            TeacherAfter = MigrationExecutor(connection).loader.project_state(after).apps.get_model('students', 'Teachers')
            migrated = TeacherAfter.objects.get(pk=teacher.pk)
            self.assertEqual(migrated.jcr_name, 'Paolo Garcia')
            self.assertEqual(migrated.jcr_address, 'Taguig City')
            self.assertEqual(migrated.jcr_subject, '')
        finally:
            executor = MigrationExecutor(connection)
            executor.migrate(executor.loader.graph.leaf_nodes())
