from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, router, transaction
from django.db.models.functions import Lower
from django.utils import timezone


jcr_age_validators = [MinValueValidator(1), MaxValueValidator(120)]


class Course(models.Model):
    jcr_code = models.CharField('course code', max_length=80, unique=True)
    jcr_name = models.CharField('course name', max_length=150, blank=True)

    class Meta:
        ordering = ['jcr_code']
        constraints = [models.UniqueConstraint(Lower('jcr_code'), name='jcr_course_code_ci_unique')]

    def __str__(self):
        return f'{self.jcr_code} - {self.jcr_name}' if self.jcr_name else self.jcr_code


class Subject(models.Model):
    jcr_name = models.CharField('subject name', max_length=100, unique=True)

    class Meta:
        ordering = ['jcr_name']
        constraints = [models.UniqueConstraint(Lower('jcr_name'), name='jcr_subject_name_ci_unique')]

    def __str__(self):
        return self.jcr_name


class StudentIDSequence(models.Model):
    """A locked counter prevents concurrent student registrations sharing an ID."""

    jcr_prefix = models.CharField(max_length=5, primary_key=True)
    jcr_last_number = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = 'student_id_sequences'

    @classmethod
    def next_id(cls, using):
        jcr_prefix = f'{timezone.localdate():%y}-SC'
        # The caller's transaction covers both this counter and the new student.
        cls.objects.using(using).get_or_create(jcr_prefix=jcr_prefix)
        jcr_counter = cls.objects.using(using).select_for_update().get(pk=jcr_prefix)
        jcr_counter.jcr_last_number += 1
        jcr_counter.save(using=using, update_fields=['jcr_last_number'])
        return f'{jcr_prefix}-{jcr_counter.jcr_last_number:04d}'


class Students(models.Model):
    class YearLevel(models.IntegerChoices):
        FIRST = 1, '1st year'
        SECOND = 2, '2nd year'
        THIRD = 3, '3rd year'
        FOURTH = 4, '4th year'

    id = models.BigAutoField(primary_key=True)
    jcr_student_id = models.CharField('student ID', max_length=20, unique=True, editable=False, blank=True)
    jcr_first_name = models.CharField('first name', max_length=100, default='')
    jcr_middle_name = models.CharField('middle name', max_length=100, blank=True, default='')
    jcr_last_name = models.CharField('last name', max_length=100, default='')
    jcr_name = models.CharField('full name', max_length=302, editable=False, blank=True)
    jcr_address = models.TextField('address', max_length=500, default='')
    jcr_user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='jcr_student', verbose_name='sign-in account',
    )
    # Legacy records may lack an age; the record form requires it on create/edit.
    jcr_age = models.PositiveSmallIntegerField('age', null=True, blank=True, validators=jcr_age_validators)
    jcr_course = models.CharField('course', max_length=80)
    jcr_email = models.EmailField('email', unique=True)
    jcr_year_level = models.PositiveSmallIntegerField(
        'year level', choices=YearLevel.choices, default=1,
        validators=[MinValueValidator(1), MaxValueValidator(4)],
    )

    class Meta:
        db_table = 'students'
        ordering = ['jcr_student_id', 'id']
        verbose_name = 'student'
        verbose_name_plural = 'students'
        constraints = [
            models.UniqueConstraint(Lower('jcr_email'), name='jcr_student_email_ci_unique'),
            models.UniqueConstraint(Lower('jcr_student_id'), name='jcr_student_id_ci_unique'),
            models.CheckConstraint(condition=models.Q(jcr_year_level__gte=1, jcr_year_level__lte=4), name='jcr_student_year_1_to_4'),
            models.CheckConstraint(condition=models.Q(jcr_age__isnull=True) | models.Q(jcr_age__gte=1, jcr_age__lte=120), name='jcr_student_age_valid'),
        ]

    def __str__(self):
        return self.jcr_name

    def save(self, *args, **kwargs):
        if self.jcr_first_name or self.jcr_last_name:
            self.jcr_name = ' '.join(
                jcr_part.strip() for jcr_part in
                (self.jcr_first_name, self.jcr_middle_name, self.jcr_last_name) if jcr_part.strip()
            )
            if kwargs.get('update_fields') is not None:
                kwargs['update_fields'] = set(kwargs['update_fields']) | {'jcr_name'}
        if not self.jcr_student_id:
            jcr_database = kwargs.get('using') or router.db_for_write(type(self), instance=self)
            with transaction.atomic(using=jcr_database):
                self.jcr_student_id = StudentIDSequence.next_id(jcr_database)
                try:
                    return super().save(*args, **kwargs)
                except Exception:
                    # A rolled-back insert must not retain an unreserved ID.
                    self.jcr_student_id = ''
                    raise
        return super().save(*args, **kwargs)


class TeacherIDSequence(models.Model):
    """Reserve teacher numbers in the same transaction as the new record."""

    jcr_prefix = models.CharField(max_length=4, primary_key=True, default='T-SC')
    jcr_last_number = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = 'teacher_id_sequences'

    @classmethod
    def next_id(cls, using):
        cls.objects.using(using).get_or_create(jcr_prefix='T-SC')
        counter = cls.objects.using(using).select_for_update().get(pk='T-SC')
        while True:
            counter.jcr_last_number += 1
            teacher_id = f'T-SC-{counter.jcr_last_number:04d}'
            if not Teachers.objects.using(using).filter(jcr_teacher_id__iexact=teacher_id).exists():
                break
        counter.save(using=using, update_fields=['jcr_last_number'])
        return teacher_id


class Teachers(models.Model):
    id = models.BigAutoField(primary_key=True)
    jcr_user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='jcr_teacher', verbose_name='sign-in account',
    )
    jcr_teacher_id = models.CharField('teacher ID', max_length=20, unique=True, editable=False, blank=True)
    jcr_first_name = models.CharField('first name', max_length=100, default='')
    jcr_middle_name = models.CharField('middle name', max_length=100, blank=True, default='')
    jcr_last_name = models.CharField('last name', max_length=100, default='')
    jcr_name = models.CharField('full name', max_length=302, editable=False, blank=True)
    jcr_age = models.PositiveSmallIntegerField('age', validators=jcr_age_validators)
    jcr_email = models.EmailField('email', unique=True)
    jcr_department = models.CharField('department', max_length=80)
    jcr_subject = models.CharField('subject', max_length=100, default='')
    jcr_address = models.TextField('address', max_length=500, default='')

    class Meta:
        db_table = 'teachers'
        ordering = ['jcr_teacher_id', 'id']
        verbose_name = 'teacher'
        verbose_name_plural = 'teachers'
        constraints = [
            models.UniqueConstraint(Lower('jcr_email'), name='jcr_teacher_email_ci_unique'),
            models.UniqueConstraint(Lower('jcr_teacher_id'), name='jcr_teacher_id_ci_unique'),
            models.CheckConstraint(condition=models.Q(jcr_age__gte=1, jcr_age__lte=120), name='jcr_teacher_age_valid'),
        ]

    def __str__(self):
        return self.jcr_name

    def save(self, *args, **kwargs):
        if self.jcr_first_name or self.jcr_last_name:
            self.jcr_name = ' '.join(
                part.strip() for part in
                (self.jcr_first_name, self.jcr_middle_name, self.jcr_last_name) if part.strip()
            )
            if kwargs.get('update_fields') is not None:
                kwargs['update_fields'] = set(kwargs['update_fields']) | {'jcr_name'}
        if not self.jcr_teacher_id:
            database = kwargs.get('using') or router.db_for_write(type(self), instance=self)
            with transaction.atomic(using=database):
                self.jcr_teacher_id = TeacherIDSequence.next_id(database)
                try:
                    return super().save(*args, **kwargs)
                except Exception:
                    self.jcr_teacher_id = ''
                    raise
        return super().save(*args, **kwargs)
