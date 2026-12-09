from django.contrib import admin

from .forms import CourseForm, StudentForm, SubjectForm
from .models import Course, Students, Subject


@admin.register(Course)
class JCRCourseAdmin(admin.ModelAdmin):
    form = CourseForm
    list_display = ('jcr_code', 'jcr_name')
    search_fields = ('jcr_code', 'jcr_name')

    def save_model(self, request, obj, form, change):
        old_code = Course.objects.get(pk=obj.pk).jcr_code if change else None
        super().save_model(request, obj, form, change)
        if old_code and old_code != obj.jcr_code:
            Students.objects.filter(jcr_course__iexact=old_code).update(jcr_course=obj.jcr_code)


@admin.register(Subject)
class JCRSubjectAdmin(admin.ModelAdmin):
    form = SubjectForm
    list_display = ('jcr_name',)
    search_fields = ('jcr_name',)


@admin.register(Students)
class JCRStudentsAdmin(admin.ModelAdmin):
    form = StudentForm
    list_display = ('id', 'jcr_student_id', 'full_name', 'jcr_age', 'jcr_email', 'jcr_year_level', 'jcr_course', 'jcr_address')
    search_fields = ('jcr_student_id', 'jcr_first_name', 'jcr_middle_name', 'jcr_last_name', 'jcr_email')
    readonly_fields = ('jcr_student_id',)
    list_filter = ('jcr_course', 'jcr_year_level')
    list_per_page = 10
