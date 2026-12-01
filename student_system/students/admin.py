from django.contrib import admin

from .forms import CourseForm, StudentForm, SubjectForm, TeacherForm
from .models import Course, Students, Subject, Teachers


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

    def save_model(self, request, obj, form, change):
        old_name = Subject.objects.get(pk=obj.pk).jcr_name if change else None
        super().save_model(request, obj, form, change)
        if old_name and old_name != obj.jcr_name:
            Teachers.objects.filter(jcr_subject__iexact=old_name).update(jcr_subject=obj.jcr_name)


@admin.register(Students)
class JCRStudentsAdmin(admin.ModelAdmin):
    form = StudentForm
    list_display = ('jcr_student_id', 'jcr_name', 'jcr_age', 'jcr_email', 'jcr_course', 'jcr_year_level')
    search_fields = ('jcr_student_id', 'jcr_name', 'jcr_email')
    readonly_fields = ('jcr_student_id',)
    list_filter = ('jcr_course', 'jcr_year_level')
    list_per_page = 10


@admin.register(Teachers)
class JCRTeachersAdmin(admin.ModelAdmin):
    form = TeacherForm
    list_display = ('jcr_teacher_id', 'jcr_name', 'jcr_age', 'jcr_email', 'jcr_department', 'jcr_subject')
    search_fields = ('jcr_teacher_id', 'jcr_name', 'jcr_email')
    readonly_fields = ('jcr_teacher_id',)
    list_filter = ('jcr_department', 'jcr_subject')
    list_per_page = 10
