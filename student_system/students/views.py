from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.views import LoginView
from django.core.paginator import Paginator
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from teacher.models import Teachers

from .access import account_record, campus_required, campus_role, populate_account_records
from .forms import AccountCreationForm, CampusAuthenticationForm, CourseForm, StudentForm, SubjectForm, save_valid_form
from .models import Course, Students, Subject, jcr_search_records


def jcr_record_form(request, jcr_model, jcr_form_class, jcr_kind, pk=None, *, template_name=None):
    jcr_record = get_object_or_404(jcr_model, pk=pk) if pk is not None else None
    jcr_form = jcr_form_class(request.POST if request.method == 'POST' else None, instance=jcr_record)
    saved = save_valid_form(jcr_form, 'This ID or email was just registered by another request. Please check your entries.')
    if saved is not None:
        jcr_id = getattr(saved, f'jcr_{jcr_kind}_id')
        messages.success(request, f'{jcr_kind.title()} record {jcr_id} {"updated" if jcr_record else "created"} successfully.')
        return redirect(f'{jcr_kind}_list')
    return render(request, template_name or f'{jcr_kind}_form.html', {
        'section': f'{jcr_kind}s', 'kind': jcr_kind, 'form': jcr_form,
        'title': f'{"Edit" if jcr_record else "Add"} {jcr_kind}',
        'record': jcr_record, 'list_url': f'{jcr_kind}_list',
        'student_id_example': f'{timezone.localdate():%y}-SC-0001',
        'teacher_id_format': 'T-SC-0001',
    })


def jcr_record_delete(request, jcr_model, jcr_kind, pk, *, template_name=None):
    jcr_record = get_object_or_404(jcr_model, pk=pk)
    if request.method == 'POST':
        jcr_record.delete()
        messages.success(request, f'{jcr_kind.title()} record deleted successfully.')
        return redirect(f'{jcr_kind}_list')
    return render(request, template_name or f'{jcr_kind}_confirm_delete.html', {
        'section': f'{jcr_kind}s', 'kind': jcr_kind, 'record': jcr_record, 'list_url': f'{jcr_kind}_list',
    })


@campus_required('admin', 'student', 'teacher')
def home(request):
    if campus_role(request.user) == 'student':
        return redirect('my_profile')
    return render(request, 'students/home.html', {
        'section': 'home', 'teacher_count': Teachers.objects.count(), **Students.dashboard_summary(),
    })


@campus_required('admin', 'student', 'teacher')
def about(request):
    return render(request, 'students/about.html', {'section': 'about'})


@campus_required('admin')
def academic_list(request, kind):
    model = Course if kind == 'course' else Subject
    template = 'students/course_list.html' if kind == 'course' else 'students/home.html'
    return render(request, template, {
        'section': f'{kind}s', 'kind': kind,
        'page_obj': Paginator(model.objects.all(), 10).get_page(request.GET.get('page')),
        'list_url': f'{kind}_list', 'create_url': f'{kind}_create',
    })


@campus_required('admin', methods=('GET', 'POST', 'HEAD'))
def academic_create(request, kind):
    form_class = CourseForm if kind == 'course' else SubjectForm
    form = form_class(request.POST if request.method == 'POST' else None)
    record = save_valid_form(form, f'This {kind} was just registered. Please check the list.')
    if record is not None:
        messages.success(request, f'{kind.title()} {record} added successfully.')
        return redirect(f'{kind}_list')
    template_name = 'students/home.html' if kind == 'subject' else 'students/course_form.html'
    return render(request, template_name, {
        'section': f'{kind}s', 'kind': kind, 'form': form, 'list_url': f'{kind}_list',
    })


@campus_required('admin', 'teacher')
def student_list(request):
    jcr_query = request.GET.get('q', '').strip()
    jcr_records = jcr_search_records(Students, 'student', jcr_query)
    jcr_course = request.GET.get('course', '').strip()
    jcr_year = request.GET.get('year_level', '').strip()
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


@campus_required('admin', 'teacher', methods=('GET', 'POST', 'HEAD'))
def student_form(request, pk=None):
    return jcr_record_form(request, Students, StudentForm, 'student', pk)


@campus_required('admin', methods=('GET', 'POST', 'HEAD'))
def student_delete(request, pk):
    return jcr_record_delete(request, Students, 'student', pk)


@campus_required('admin', 'teacher', 'student')
def student_detail(request, pk):
    role = campus_role(request.user)
    jcr_record = get_object_or_404(Students, pk=pk)
    if role == 'student' and account_record(request.user, 'student') != jcr_record:
        raise PermissionDenied('You can view only your own student profile.')
    return render(request, 'students/record_detail.html', {
        'section': 'profile' if role == 'student' else 'students',
        'kind': 'student', 'record': jcr_record,
        'can_edit_record': role in ('admin', 'teacher'),
        'list_url': 'student_list', 'update_url': 'student_update', 'delete_url': 'student_delete',
    })


class CampusLoginView(LoginView):
    template_name = 'students/login.html'
    authentication_form = CampusAuthenticationForm
    redirect_authenticated_user = True


@campus_required('admin', 'student', 'teacher')
def my_profile(request):
    jcr_role = campus_role(request.user)
    if jcr_role == 'admin':
        return redirect('home')
    jcr_record = account_record(request.user, jcr_role)
    return redirect(f'{jcr_role}_detail', pk=jcr_record.pk)


@campus_required('admin')
def account_list(request):
    jcr_accounts = get_user_model().objects.filter(
        Q(is_staff=True) | Q(is_superuser=True) | Q(groups__name__startswith='sis:student:')
        | Q(groups__name__startswith='sis:teacher:')
    ).distinct().order_by('username').prefetch_related('groups')
    jcr_page = Paginator(jcr_accounts, 10).get_page(request.GET.get('page'))
    populate_account_records(jcr_page)
    return render(request, 'students/account_list.html', {
        'section': 'accounts', 'page_obj': jcr_page, 'kind': 'account',
    })


@campus_required('admin', methods=('GET', 'POST', 'HEAD'))
def account_create(request):
    jcr_form = AccountCreationForm(request.POST if request.method == 'POST' else None)
    user = save_valid_form(jcr_form, 'This username or record was just linked to an account. Choose another.')
    if user is not None:
        role = jcr_form.cleaned_data['role']
        record = jcr_form.cleaned_data[role]
        messages.success(request, f'{role.title()} sign-in account created for {record.full_name}.')
        return redirect('account_list')
    return render(request, 'students/account_form.html', {'section': 'accounts', 'form': jcr_form})
