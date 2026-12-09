"""Shared form and delete flows for student and teacher records."""

from django.contrib import messages
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone


def jcr_record_form(request, jcr_model, jcr_form_class, jcr_kind, pk=None, *, template_name=None):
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
