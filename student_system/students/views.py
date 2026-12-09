from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.views import LoginView
from django.core.paginator import Paginator
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import Case, Count, Q, Value, When
from django.db.models.functions import Concat
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_safe

from .access import campus_required, campus_role
from .accounts import account_record, link_account, record_account
from .forms import AccountCreationForm, CampusAuthenticationForm, CourseForm, StudentForm, SubjectForm, TeacherForm
from .models import Course, Students, Subject, Teachers


@campus_required('admin', 'student', 'teacher')
@require_safe
def home(request):
    if campus_role(request.user) == 'student':
        return redirect('my_profile')
    jcr_courses = list(Students.objects.values('jcr_course').annotate(total=Count('pk')).order_by('-total', 'jcr_course'))
    jcr_total = Students.objects.count()
    for jcr_course in jcr_courses:
        jcr_course['percent'] = round(jcr_course['total'] / jcr_total * 100) if jcr_total else 0
    return render(request, 'students/home.html', {
        'section': 'home', 'student_count': jcr_total,
        'teacher_count': Teachers.objects.count(), 'course_count': len(jcr_courses),
        'courses': jcr_courses, 'recent_students': Students.objects.order_by('-pk')[:5],
        'year_counts': [
            {'label': jcr_label, 'total': Students.objects.filter(jcr_year_level=jcr_year).count()}
            for jcr_year, jcr_label in Students.YearLevel.choices
        ],
    })


@campus_required('admin', 'student', 'teacher')
@require_safe
def about(request):
    return render(request, 'students/about.html', {'section': 'about'})


@campus_required('admin')
@require_safe
def catalog_list(request, kind):
    model = Course if kind == 'course' else Subject
    page = Paginator(model.objects.all(), 10).get_page(request.GET.get('page'))
    return render(request, 'students/catalog_list.html', {
        'section': f'{kind}s', 'kind': kind, 'page_obj': page,
        'list_url': f'{kind}_list', 'create_url': f'{kind}_create',
    })


@campus_required('admin')
@require_http_methods(['GET', 'POST', 'HEAD'])
def catalog_create(request, kind):
    form_class = CourseForm if kind == 'course' else SubjectForm
    form = form_class(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        try:
            with transaction.atomic():
                record = form.save()
        except IntegrityError:
            form.add_error(None, f'This {kind} was just registered. Please check the list.')
        else:
            messages.success(request, f'{kind.title()} {record} added successfully.')
            return redirect(f'{kind}_list')
    return render(request, 'students/catalog_form.html', {
        'section': f'{kind}s', 'kind': kind, 'form': form, 'list_url': f'{kind}_list',
    })


@campus_required('admin', 'teacher')
@require_safe
def student_list(request):
    jcr_records = Students.objects.annotate(search_name=Concat(
        'jcr_first_name', Value(' '), Case(
            When(jcr_middle_name='', then=Value('')),
            default=Concat('jcr_middle_name', Value(' ')),
        ), 'jcr_last_name',
    ))
    jcr_query = request.GET.get('q', '').strip()
    jcr_course = request.GET.get('course', '').strip()
    jcr_year = request.GET.get('year_level', '').strip()
    if jcr_query:
        jcr_records = jcr_records.filter(
            Q(jcr_student_id__icontains=jcr_query) | Q(jcr_email__icontains=jcr_query)
            | Q(jcr_first_name__icontains=jcr_query) | Q(jcr_middle_name__icontains=jcr_query)
            | Q(jcr_last_name__icontains=jcr_query)
            | Q(search_name__icontains=jcr_query)
        )
    if jcr_course:
        jcr_records = jcr_records.filter(jcr_course__iexact=jcr_course)
    if jcr_year:
        if jcr_year in ('1', '2', '3', '4'):
            jcr_records = jcr_records.filter(jcr_year_level=int(jcr_year))
        else:
            jcr_records = jcr_records.none()
    jcr_page = Paginator(jcr_records, 10).get_page(request.GET.get('page'))
    return render(request, 'student_list.html', {
        'section': 'students', 'kind': 'student', 'page_obj': jcr_page,
        'jcr_students': jcr_page.object_list, 'q': jcr_query, 'selected_course': jcr_course,
        'selected_year': jcr_year,
        'course_options': Students.objects.order_by('jcr_course').values_list('jcr_course', flat=True).distinct(),
        'year_options': Students.YearLevel.choices, 'total_count': Students.objects.count(),
        'list_url': 'student_list', 'create_url': 'student_create',
    })


@campus_required('admin')
@require_safe
def teacher_list(request):
    jcr_records = Teachers.objects.annotate(search_name=Concat(
        'jcr_first_name', Value(' '), Case(
            When(jcr_middle_name='', then=Value('')),
            default=Concat('jcr_middle_name', Value(' ')),
        ), 'jcr_last_name',
    ))
    jcr_query = request.GET.get('q', '').strip()
    jcr_department = request.GET.get('department', '').strip()
    if jcr_query:
        jcr_records = jcr_records.filter(
            Q(jcr_teacher_id__icontains=jcr_query) | Q(jcr_email__icontains=jcr_query)
            | Q(jcr_first_name__icontains=jcr_query) | Q(jcr_middle_name__icontains=jcr_query)
            | Q(jcr_last_name__icontains=jcr_query)
            | Q(search_name__icontains=jcr_query)
        )
    if jcr_department:
        jcr_records = jcr_records.filter(jcr_department__iexact=jcr_department)
    jcr_page = Paginator(jcr_records, 10).get_page(request.GET.get('page'))
    return render(request, 'students/teacher_list.html', {
        'section': 'teachers', 'kind': 'teacher', 'page_obj': jcr_page,
        'q': jcr_query, 'selected_department': jcr_department,
        'department_options': Teachers.objects.order_by('jcr_department').values_list('jcr_department', flat=True).distinct(),
        'total_count': Teachers.objects.count(), 'list_url': 'teacher_list', 'create_url': 'teacher_create',
    })


def jcr_record_form(request, jcr_model, jcr_form_class, jcr_kind, pk=None):
    jcr_record = get_object_or_404(jcr_model, pk=pk) if pk is not None else None
    jcr_form = jcr_form_class(request.POST if request.method == 'POST' else None, instance=jcr_record)
    if request.method == 'POST' and jcr_form.is_valid():
        try:
            with transaction.atomic():
                jcr_form.save()
        except IntegrityError:
            jcr_form.add_error(None, 'This ID or email was just registered by another request. Please check your entries.')
        else:
            jcr_saved = jcr_form.instance
            jcr_id = jcr_saved.jcr_student_id if jcr_kind == 'student' else jcr_saved.jcr_teacher_id
            messages.success(request, f'{jcr_kind.title()} record {jcr_id} {"updated" if jcr_record else "created"} successfully.')
            return redirect(f'{jcr_kind}_list')
    return render(request, f'{jcr_kind}_form.html', {
        'section': f'{jcr_kind}s', 'kind': jcr_kind, 'form': jcr_form,
        'title': f'{"Edit" if jcr_record else "Add"} {jcr_kind}',
        'record': jcr_record, 'list_url': f'{jcr_kind}_list',
        'student_id_example': f'{timezone.localdate():%y}-SC-0001',
        'teacher_id_format': 'T-SC-0001',
    })


@campus_required('admin', 'teacher')
@require_http_methods(['GET', 'POST', 'HEAD'])
def student_create(request):
    return jcr_record_form(request, Students, StudentForm, 'student')


@campus_required('admin', 'teacher')
@require_http_methods(['GET', 'POST', 'HEAD'])
def student_update(request, pk):
    return jcr_record_form(request, Students, StudentForm, 'student', pk)


@campus_required('admin')
@require_http_methods(['GET', 'POST', 'HEAD'])
def teacher_create(request):
    return jcr_record_form(request, Teachers, TeacherForm, 'teacher')


@campus_required('admin')
@require_http_methods(['GET', 'POST', 'HEAD'])
def teacher_update(request, pk):
    return jcr_record_form(request, Teachers, TeacherForm, 'teacher', pk)


def jcr_record_delete(request, jcr_model, jcr_kind, pk):
    jcr_record = get_object_or_404(jcr_model, pk=pk)
    if request.method == 'POST':
        jcr_record.delete()
        messages.success(request, f'{jcr_kind.title()} record deleted successfully.')
        return redirect(f'{jcr_kind}_list')
    return render(request, f'{jcr_kind}_confirm_delete.html', {
        'section': f'{jcr_kind}s', 'kind': jcr_kind, 'record': jcr_record, 'list_url': f'{jcr_kind}_list',
    })


@campus_required('admin')
@require_http_methods(['GET', 'POST', 'HEAD'])
def student_delete(request, pk):
    return jcr_record_delete(request, Students, 'student', pk)


@campus_required('admin')
@require_http_methods(['GET', 'POST', 'HEAD'])
def teacher_delete(request, pk):
    return jcr_record_delete(request, Teachers, 'teacher', pk)


@campus_required('admin', 'teacher', 'student')
@require_safe
def student_detail(request, pk):
    jcr_record = get_object_or_404(Students, pk=pk)
    if campus_role(request.user) == 'student' and account_record(request.user, 'student') != jcr_record:
        raise PermissionDenied('You can view only your own student profile.')
    return render(request, 'students/record_detail.html', {
        'section': 'profile' if campus_role(request.user) == 'student' else 'students',
        'kind': 'student', 'record': jcr_record,
        'can_edit_record': campus_role(request.user) in ('admin', 'teacher'),
        'list_url': 'student_list', 'update_url': 'student_update', 'delete_url': 'student_delete',
    })


@campus_required('admin', 'teacher')
@require_safe
def teacher_detail(request, pk):
    jcr_record = get_object_or_404(Teachers, pk=pk)
    if campus_role(request.user) == 'teacher' and account_record(request.user, 'teacher') != jcr_record:
        raise PermissionDenied('You can view only your own teacher profile.')
    return render(request, 'students/record_detail.html', {
        'section': 'profile' if campus_role(request.user) == 'teacher' else 'teachers',
        'kind': 'teacher', 'record': jcr_record, 'can_edit_record': campus_role(request.user) == 'admin',
        'list_url': 'teacher_list', 'update_url': 'teacher_update', 'delete_url': 'teacher_delete',
    })


class CampusLoginView(LoginView):
    template_name = 'students/login.html'
    authentication_form = CampusAuthenticationForm
    redirect_authenticated_user = True


@campus_required('admin', 'student', 'teacher')
@require_safe
def my_profile(request):
    jcr_role = campus_role(request.user)
    if jcr_role == 'admin':
        return redirect('home')
    jcr_record = account_record(request.user, jcr_role)
    return redirect(f'{jcr_role}_detail', pk=jcr_record.pk)


@campus_required('admin')
@require_safe
def account_list(request):
    jcr_accounts = get_user_model().objects.filter(
        Q(is_staff=True) | Q(is_superuser=True) | Q(groups__name__startswith='sis:student:')
        | Q(groups__name__startswith='sis:teacher:')
    ).distinct().order_by('username')
    jcr_page = Paginator(jcr_accounts, 10).get_page(request.GET.get('page'))
    for account in jcr_page:
        account.jcr_student = account_record(account, 'student')
        account.jcr_teacher = account_record(account, 'teacher')
    return render(request, 'students/account_list.html', {
        'section': 'accounts', 'page_obj': jcr_page, 'kind': 'account',
    })


@campus_required('admin')
@require_http_methods(['GET', 'POST', 'HEAD'])
def account_create(request):
    jcr_form = AccountCreationForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and jcr_form.is_valid():
        jcr_role = jcr_form.cleaned_data['role']
        jcr_selected = jcr_form.cleaned_data[jcr_role]
        try:
            with transaction.atomic():
                jcr_record = type(jcr_selected).objects.select_for_update().get(pk=jcr_selected.pk)
                if record_account(jcr_record):
                    jcr_form.add_error(jcr_role, 'This record already has a sign-in account.')
                else:
                    jcr_user = jcr_form.save(commit=False)
                    jcr_user.email = jcr_record.jcr_email
                    jcr_user.save()
                    link_account(jcr_record, jcr_user)
        except IntegrityError:
            jcr_form.add_error(None, 'This username or record was just linked to an account. Choose another.')
        else:
            if not jcr_form.errors:
                messages.success(request, f'{jcr_role.title()} sign-in account created for {jcr_record.full_name}.')
                return redirect('account_list')
    return render(request, 'students/account_form.html', {'section': 'accounts', 'form': jcr_form})
