from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Case, Q, Value, When
from django.db.models.functions import Concat
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_http_methods, require_safe

from students.access import campus_required, campus_role
from students.accounts import account_record
from students.models import Teachers
from students.record_views import jcr_record_delete, jcr_record_form

from .forms import TeacherForm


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
    return render(request, 'teacher/teacher_list.html', {
        'section': 'teachers', 'kind': 'teacher', 'page_obj': jcr_page,
        'q': jcr_query, 'selected_department': jcr_department,
        'department_options': Teachers.objects.order_by('jcr_department').values_list('jcr_department', flat=True).distinct(),
        'total_count': Teachers.objects.count(), 'list_url': 'teacher_list', 'create_url': 'teacher_create',
    })


@campus_required('admin')
@require_http_methods(['GET', 'POST', 'HEAD'])
def teacher_create(request):
    return jcr_record_form(
        request, Teachers, TeacherForm, 'teacher', template_name='teacher/teacher_form.html',
    )


@campus_required('admin')
@require_http_methods(['GET', 'POST', 'HEAD'])
def teacher_update(request, pk):
    return jcr_record_form(
        request, Teachers, TeacherForm, 'teacher', pk, template_name='teacher/teacher_form.html',
    )


@campus_required('admin')
@require_http_methods(['GET', 'POST', 'HEAD'])
def teacher_delete(request, pk):
    return jcr_record_delete(
        request, Teachers, 'teacher', pk, template_name='teacher/teacher_confirm_delete.html',
    )


@campus_required('admin', 'teacher')
@require_safe
def teacher_detail(request, pk):
    jcr_record = get_object_or_404(Teachers, pk=pk)
    if campus_role(request.user) == 'teacher' and account_record(request.user, 'teacher') != jcr_record:
        raise PermissionDenied('You can view only your own teacher profile.')
    return render(request, 'teacher/teacher_detail.html', {
        'section': 'profile' if campus_role(request.user) == 'teacher' else 'teachers',
        'kind': 'teacher', 'record': jcr_record, 'can_edit_record': campus_role(request.user) == 'admin',
        'list_url': 'teacher_list', 'update_url': 'teacher_update', 'delete_url': 'teacher_delete',
    })
