from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, render

from students.access import account_record, campus_required, campus_role
from students.models import jcr_search_records
from students.views import jcr_record_delete, jcr_record_form

from .forms import TeacherForm
from .models import Teachers


@campus_required('admin')
def teacher_list(request):
    jcr_query = request.GET.get('q', '').strip()
    jcr_records = jcr_search_records(Teachers, 'teacher', jcr_query)
    jcr_department = request.GET.get('department', '').strip()
    if jcr_department:
        jcr_records = jcr_records.filter(jcr_department__iexact=jcr_department)
    jcr_page = Paginator(jcr_records, 10).get_page(request.GET.get('page'))
    return render(request, 'teacher/teacher_list.html', {
        'section': 'teachers', 'kind': 'teacher', 'page_obj': jcr_page,
        'q': jcr_query, 'selected_department': jcr_department,
        'department_options': Teachers.objects.order_by('jcr_department').values_list('jcr_department', flat=True).distinct(),
        'total_count': Teachers.objects.count(), 'list_url': 'teacher_list', 'create_url': 'teacher_create',
    })


@campus_required('admin', methods=('GET', 'POST', 'HEAD'))
def teacher_form(request, pk=None):
    return jcr_record_form(
        request, Teachers, TeacherForm, 'teacher', pk, template_name='teacher/teacher_form.html',
    )


@campus_required('admin', methods=('GET', 'POST', 'HEAD'))
def teacher_delete(request, pk):
    return jcr_record_delete(
        request, Teachers, 'teacher', pk, template_name='teacher/teacher_confirm_delete.html',
    )


@campus_required('admin', 'teacher')
def teacher_detail(request, pk):
    role = campus_role(request.user)
    jcr_record = get_object_or_404(Teachers, pk=pk)
    if role == 'teacher' and account_record(request.user, 'teacher') != jcr_record:
        raise PermissionDenied('You can view only your own teacher profile.')
    return render(request, 'teacher/teacher_detail.html', {
        'section': 'profile' if role == 'teacher' else 'teachers',
        'kind': 'teacher', 'record': jcr_record, 'can_edit_record': role == 'admin',
        'list_url': 'teacher_list', 'update_url': 'teacher_update', 'delete_url': 'teacher_delete',
    })
