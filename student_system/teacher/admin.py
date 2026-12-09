from django.contrib import admin

from students.models import Teachers

from .forms import TeacherForm


@admin.register(Teachers)
class JCRTeachersAdmin(admin.ModelAdmin):
    form = TeacherForm
    list_display = ('id', 'jcr_teacher_id', 'full_name', 'jcr_age', 'jcr_email', 'jcr_department', 'jcr_address')
    search_fields = ('jcr_teacher_id', 'jcr_first_name', 'jcr_middle_name', 'jcr_last_name', 'jcr_email', 'jcr_address')
    readonly_fields = ('jcr_teacher_id',)
    list_filter = ('jcr_department',)
    list_per_page = 10
