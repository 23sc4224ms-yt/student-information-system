from concurrent.futures import ThreadPoolExecutor
from datetime import date
from threading import Barrier
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import connections
from django.test import Client, TestCase, TransactionTestCase
from django.urls import reverse

from teacher.forms import TeacherForm

from .accounts import link_account, record_account
from .forms import StudentForm
from .models import StudentIDSequence, Students, Subject, TeacherIDSequence, Teachers
from .tests import jcr_student_data, jcr_teacher_data


def jcr_auto_student_data(index=1, **changes):
    data = jcr_student_data(index, **changes)
    data.pop('jcr_student_id', None)
    return data


class JCRAutomaticStudentTests(TestCase):
    def test_ids_increment_and_are_not_reused_after_delete(self):
        with patch('students.models.timezone.localdate', return_value=date(2026, 12, 2)):
            first = Students.objects.create(**jcr_auto_student_data(1))
            second = Students.objects.create(**jcr_auto_student_data(2))
            self.assertEqual(first.jcr_student_id, '26-SC-0001')
            self.assertEqual(second.jcr_student_id, '26-SC-0002')
            second.delete()
            third = Students.objects.create(**jcr_auto_student_data(3))
            self.assertEqual(third.jcr_student_id, '26-SC-0003')

    def test_id_does_not_change_when_editing_and_posted_id_is_ignored(self):
        form = StudentForm(data=jcr_auto_student_data())
        self.assertTrue(form.is_valid(), form.errors)
        record = form.save()
        old_id = record.jcr_student_id
        form = StudentForm(data=jcr_student_data(jcr_student_id='FAKE-9999', jcr_first_name='Edited'), instance=record)
        self.assertNotIn('jcr_student_id', form.fields)
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        record.refresh_from_db()
        self.assertEqual(record.jcr_student_id, old_id)
        self.assertEqual(record.full_name, 'Edited Student 1')

    def test_middle_name_optional_and_full_name_combined(self):
        self.assertFalse(StudentForm().fields['jcr_middle_name'].required)
        self.assertFalse(TeacherForm().fields['jcr_middle_name'].required)
        self.assertEqual(StudentForm().fields['jcr_middle_name'].widget.attrs.get('placeholder'), 'Middle name')
        self.assertEqual(TeacherForm().fields['jcr_middle_name'].widget.attrs.get('placeholder'), 'Middle name')
        for middle, expected in (('', 'Maria Santos'), ('  Ana  ', 'Maria Ana Santos')):
            form = StudentForm(data=jcr_auto_student_data(jcr_first_name='  Maria ', jcr_middle_name=middle, jcr_last_name=' Santos '))
            self.assertTrue(form.is_valid(), form.errors)
            record = form.save(commit=False)
            record.save()
            self.assertEqual(record.full_name, expected)
            record.delete()

    def test_required_name_address_email_and_course(self):
        for field in ('jcr_first_name', 'jcr_last_name', 'jcr_address', 'jcr_email', 'jcr_course'):
            with self.subTest(field=field):
                form = StudentForm(data=jcr_auto_student_data(**{field: '   '}))
                self.assertFalse(form.is_valid())
                self.assertIn(field, form.errors)
        self.assertEqual(StudentIDSequence.objects.count(), 0)

    def test_year_prefix_changes_each_year(self):
        with patch('students.models.timezone.localdate', return_value=date(2026, 12, 31)):
            first = Students.objects.create(**jcr_auto_student_data(1))
        with patch('students.models.timezone.localdate', return_value=date(2027, 1, 1)):
            second = Students.objects.create(**jcr_auto_student_data(2))
        self.assertEqual(first.jcr_student_id, '26-SC-0001')
        self.assertEqual(second.jcr_student_id, '27-SC-0002')
        self.assertEqual((first.pk, second.pk), (1, 2))


class JCRStudentIDConcurrencyTests(TransactionTestCase):
    def test_simultaneous_registrations_get_different_sequential_ids(self):
        barrier = Barrier(2)

        def register(index):
            try:
                barrier.wait(timeout=10)
                return Students.objects.create(**jcr_auto_student_data(index)).jcr_student_id
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as executor:
            ids = list(executor.map(register, (1, 2)))
        self.assertEqual(len(set(ids)), 2)
        self.assertEqual(sorted(value.rsplit('-', 1)[1] for value in ids), ['0001', '0002'])


class JCRAutomaticTeacherTests(TestCase):
    def setUp(self):
        Subject.objects.get_or_create(jcr_name='Web Development')

    def test_ids_increment_and_deleted_numbers_are_not_reused(self):
        records = []
        for index in (1, 2):
            data = jcr_teacher_data(index)
            data.pop('jcr_teacher_id')
            records.append(Teachers.objects.create(**data))
        self.assertEqual([record.jcr_teacher_id for record in records], ['T-SC-0001', 'T-SC-0002'])
        records[1].delete()
        form = TeacherForm(data=jcr_teacher_data(3, jcr_teacher_id='FAKE-ID'))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertNotIn('jcr_teacher_id', form.fields)
        self.assertEqual(form.save().jcr_teacher_id, 'T-SC-0003')

    def test_edit_preserves_id_and_invalid_forms_do_not_reserve_numbers(self):
        invalid = TeacherForm(data=jcr_teacher_data(jcr_email=''))
        self.assertFalse(invalid.is_valid())
        self.assertEqual(TeacherIDSequence.objects.get(pk='T-SC').jcr_last_number, 0)
        form = TeacherForm(data=jcr_teacher_data())
        self.assertTrue(form.is_valid(), form.errors)
        record = form.save()
        form = TeacherForm(data=jcr_teacher_data(jcr_teacher_id='T-SC-9999', jcr_first_name='Edited', jcr_last_name='Teacher'), instance=record)
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.save().jcr_teacher_id, 'T-SC-0001')

    def test_failed_insert_rolls_back_counter_and_clears_reserved_id(self):
        existing = Teachers.objects.create(**jcr_teacher_data())
        data = jcr_teacher_data(2, jcr_email=existing.jcr_email)
        data.pop('jcr_teacher_id')
        record = Teachers(**data)
        from django.db import IntegrityError, transaction
        with self.assertRaises(IntegrityError), transaction.atomic():
            record.save()
        self.assertEqual(record.jcr_teacher_id, '')
        self.assertIsNone(record.pk)
        self.assertEqual(TeacherIDSequence.objects.get(pk='T-SC').jcr_last_number, 1)
        record.jcr_email = 'unique@email.com'
        record.save()
        self.assertEqual(record.jcr_teacher_id, 'T-SC-0002')


class JCRTeacherIDConcurrencyTests(TransactionTestCase):
    def test_simultaneous_registrations_get_different_sequential_ids(self):
        barrier = Barrier(2)

        def register(index):
            try:
                data = jcr_teacher_data(index)
                data.pop('jcr_teacher_id')
                barrier.wait(timeout=10)
                return Teachers.objects.create(**data).jcr_teacher_id
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as executor:
            ids = list(executor.map(register, (1, 2)))
        self.assertEqual(sorted(ids), ['T-SC-0001', 'T-SC-0002'])


class JCRAccountAccessTests(TestCase):
    password = 'Example!Account!Pass782'

    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        Subject.objects.get_or_create(jcr_name='Web Development')
        cls.admin = User.objects.create_user('campusadmin', password=cls.password, is_staff=True)
        cls.student_user = User.objects.create_user('campusstudent', password=cls.password)
        cls.teacher_user = User.objects.create_user('campusteacher', password=cls.password)
        cls.student = Students.objects.create(**jcr_student_data(1))
        link_account(cls.student, cls.student_user)
        cls.other_student = Students.objects.create(**jcr_student_data(2))
        cls.teacher = Teachers.objects.create(**jcr_teacher_data(1))
        link_account(cls.teacher, cls.teacher_user)
        cls.other_teacher = Teachers.objects.create(**jcr_teacher_data(2))

    def test_sign_in_for_all_three_roles(self):
        for role, user in (('admin', self.admin), ('student', self.student_user), ('teacher', self.teacher_user)):
            with self.subTest(role=role):
                self.client.logout()
                response = self.client.post(reverse('login'), {
                    'username': user.username, 'password': self.password,
                }, follow=True)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(int(self.client.session['_auth_user_id']), user.pk)
                self.assertEqual(response.context['campus_role'], role)
                destination = reverse('student_detail', args=[self.student.pk]) if role == 'student' else reverse('home')
                self.assertEqual(response.request['PATH_INFO'], destination)

    def test_login_form_only_requests_username_and_password(self):
        response = self.client.get(reverse('login'))
        self.assertEqual(list(response.context['form'].fields), ['username', 'password'])
        self.assertNotContains(response, 'name="role"')
        self.assertNotContains(response, 'Sign in as')

    def test_posted_role_cannot_change_student_or_teacher_access(self):
        for user in (self.student_user, self.teacher_user):
            self.client.logout()
            response = self.client.post(reverse('login'), {'role': 'admin', 'username': user.username, 'password': self.password})
            self.assertEqual(response.status_code, 302)
            self.assertEqual(int(self.client.session['_auth_user_id']), user.pk)
            self.assertEqual(self.client.get(reverse('account_list')).status_code, 403)
            self.assertEqual(self.client.get(reverse('teacher_list')).status_code, 403)

    def test_account_without_campus_access_cannot_sign_in(self):
        user = get_user_model().objects.create_user('unassigned', password=self.password)
        response = self.client.post(reverse('login'), {'username': user.username, 'password': self.password})
        self.assertContains(response, 'This account has no campus access.')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_wrong_password_and_inactive_account_cannot_sign_in(self):
        response = self.client.post(reverse('login'), {'username': self.student_user.username, 'password': 'incorrect'})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)
        self.student_user.is_active = False
        self.student_user.save(update_fields=['is_active'])
        self.client.post(reverse('login'), {'username': self.student_user.username, 'password': self.password})
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_anonymous_visitors_are_redirected_to_sign_in(self):
        for name in ('home', 'student_list', 'teacher_list', 'student_create', 'teacher_create', 'account_list', 'account_create', 'my_profile'):
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 302)
            self.assertTrue(response.url.startswith(reverse('login') + '?next='))
        response = self.client.post(reverse('student_create'), jcr_auto_student_data(3))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Students.objects.count(), 2)

    def test_student_can_view_only_own_profile(self):
        self.client.force_login(self.student_user)
        self.assertRedirects(self.client.get(reverse('my_profile')), reverse('student_detail', args=[self.student.pk]))
        response = self.client.get(reverse('student_detail', args=[self.student.pk]))
        self.assertContains(response, self.student.full_name)
        self.assertContains(response, self.student.jcr_address)
        self.assertNotContains(response, 'Edit record')
        self.assertNotContains(response, 'Delete record')
        self.assertEqual(self.client.get(reverse('student_detail', args=[self.other_student.pk])).status_code, 403)
        for name in ('student_list', 'teacher_list', 'student_create', 'teacher_create', 'account_list', 'account_create'):
            self.assertEqual(self.client.get(reverse(name)).status_code, 403)
        self.assertEqual(self.client.post(reverse('student_update', args=[self.student.pk]), jcr_student_data()).status_code, 403)
        self.assertEqual(self.client.post(reverse('student_delete', args=[self.student.pk])).status_code, 403)

    def test_teacher_can_add_and_edit_students_but_not_delete(self):
        self.client.force_login(self.teacher_user)
        self.assertEqual(self.client.get(reverse('student_list')).status_code, 200)
        self.assertEqual(self.client.post(reverse('student_create'), jcr_auto_student_data(3)).status_code, 302)
        created = Students.objects.get(jcr_email='student3@example.com')
        response = self.client.post(reverse('student_update', args=[created.pk]), jcr_auto_student_data(3, jcr_first_name='Updated'))
        self.assertEqual(response.status_code, 302)
        created.refresh_from_db()
        self.assertEqual(created.jcr_first_name, 'Updated')
        self.assertEqual(self.client.post(reverse('student_delete', args=[created.pk])).status_code, 403)
        self.assertTrue(Students.objects.filter(pk=created.pk).exists())
        self.assertEqual(self.client.get(reverse('teacher_detail', args=[self.teacher.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse('teacher_detail', args=[self.other_teacher.pk])).status_code, 403)
        for name in ('teacher_list', 'teacher_create', 'account_list', 'account_create'):
            self.assertEqual(self.client.get(reverse(name)).status_code, 403)
        self.assertEqual(self.client.post(reverse('teacher_update', args=[self.teacher.pk]), jcr_teacher_data()).status_code, 403)

    def test_teacher_navigation_does_not_offer_admin_actions(self):
        self.client.force_login(self.teacher_user)
        response = self.client.get(reverse('student_list'))
        self.assertContains(response, 'Add student')
        self.assertNotContains(response, 'class="icon-button delete-button"')
        self.assertNotContains(response, f'href="{reverse("account_list")}"')
        self.assertNotContains(response, f'href="{reverse("teacher_list")}"')
        for name in ('home', 'about'):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200)

    def test_admin_can_create_account_and_password_is_hashed(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse('account_create'), {
            'username': 'newstudent', 'role': 'student', 'student': self.other_student.pk,
            'password1': self.password, 'password2': self.password,
        })
        self.assertRedirects(response, reverse('account_list'))
        user = get_user_model().objects.get(username='newstudent')
        self.assertNotEqual(user.password, self.password)
        self.assertTrue(user.check_password(self.password))
        self.assertFalse(user.is_staff)
        self.other_student.refresh_from_db()
        self.assertEqual(record_account(self.other_student).pk, user.pk)
        self.client.logout()
        response = self.client.post(reverse('login'), {'username': 'newstudent', 'password': self.password})
        self.assertEqual(response.status_code, 302)

    def test_admin_can_create_teacher_account(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse('account_create'), {
            'username': 'newteacher', 'role': 'teacher', 'teacher': self.other_teacher.pk,
            'password1': self.password, 'password2': self.password,
        })
        self.assertRedirects(response, reverse('account_list'))
        self.other_teacher.refresh_from_db()
        self.assertEqual(record_account(self.other_teacher).username, 'newteacher')
        self.assertFalse(record_account(self.other_teacher).is_staff)

    def test_account_form_rejects_mismatches_existing_links_and_admin_role(self):
        self.client.force_login(self.admin)
        base = {'username': 'invalidaccount', 'password1': self.password, 'password2': self.password}
        for data in (
            {'role': 'student', 'teacher': self.other_teacher.pk},
            {'role': 'student', 'student': self.student.pk},
            {'role': 'admin'},
            {'role': 'teacher', 'teacher': self.other_teacher.pk, 'student': self.other_student.pk},
        ):
            with self.subTest(data=data):
                response = self.client.post(reverse('account_create'), {**base, **data})
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.context['form'].errors)
        self.assertFalse(get_user_model().objects.filter(username='invalidaccount').exists())

    def test_logout_requires_post_and_clears_session(self):
        self.client.force_login(self.student_user)
        self.assertEqual(self.client.get(reverse('logout')).status_code, 405)
        self.assertIn('_auth_user_id', self.client.session)
        response = self.client.post(reverse('logout'))
        self.assertRedirects(response, reverse('login'))
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_login_and_account_creation_require_csrf(self):
        client = Client(enforce_csrf_checks=True)
        self.assertEqual(client.post(reverse('login'), {'username': self.admin.username, 'password': self.password}).status_code, 403)
        client.force_login(self.admin)
        self.assertEqual(client.post(reverse('account_create'), {}).status_code, 403)

    def test_login_next_cannot_redirect_to_external_site(self):
        response = self.client.post(reverse('login'), {
            'username': self.admin.username, 'password': self.password,
            'next': 'https://external.example/steal',
        })
        self.assertEqual(response.url, reverse('home'))

    def test_password_change_retains_session_and_changes_password(self):
        self.client.force_login(self.student_user)
        new_password = 'Updated!Account!Pass934'
        response = self.client.post(reverse('password_change'), {
            'old_password': self.password, 'new_password1': new_password, 'new_password2': new_password,
        })
        self.assertRedirects(response, reverse('password_change_done'))
        self.student_user.refresh_from_db()
        self.assertTrue(self.student_user.check_password(new_password))
        self.assertIn('_auth_user_id', self.client.session)

    def test_password_pages_include_eye_toggle_template_and_script(self):
        self.client.logout()
        login_response = self.client.get(reverse('login'))
        self.assertContains(login_response, 'id="password-toggle-template"')
        self.assertContains(login_response, 'data-eye-show')
        self.assertContains(login_response, 'data-eye-hide')
        self.assertContains(login_response, 'students/js/campus.js')

        self.client.force_login(self.admin)
        for route in ('account_create', 'password_change'):
            with self.subTest(route=route):
                response = self.client.get(reverse(route))
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, 'id="password-toggle-template"')
                self.assertContains(response, 'data-eye-show')
                self.assertContains(response, 'data-eye-hide')
                self.assertContains(response, 'students/js/campus.js')
