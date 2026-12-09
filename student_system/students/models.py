from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import connections, models, router, transaction
from django.db.models import Max
from django.db.models.functions import Lower
from django.utils import timezone


jcr_age_validators = [MinValueValidator(1), MaxValueValidator(120)]


def synchronize_identity(model, database):
    connection = connections[database]
    if connection.vendor != 'postgresql':
        return
    table = connection.ops.quote_name(model._meta.db_table)
    with transaction.atomic(using=database), connection.cursor() as cursor:
        cursor.execute(f'LOCK TABLE {table} IN SHARE ROW EXCLUSIVE MODE')
        cursor.execute(
            f'SELECT setval(pg_get_serial_sequence(%s, %s), COALESCE(MAX(id), 1), MAX(id) IS NOT NULL) FROM {table}',
            [model._meta.db_table, 'id'],
        )


def save_numbered_record(instance, sequence, id_field, save, args, kwargs):
    if not instance._state.adding:
        return save(*args, **kwargs)
    database = kwargs.get('using') or router.db_for_write(type(instance), instance=instance)
    with transaction.atomic(using=database):
        school_id = sequence.next_id(database)
        instance.pk = int(school_id.rsplit('-', 1)[1])
        setattr(instance, id_field, school_id)
        try:
            result = save(*args, **kwargs)
            # A rolled-back registration must not advance PostgreSQL's identity.
            transaction.on_commit(lambda: synchronize_identity(type(instance), database), using=database)
            return result
        except Exception:
            instance.pk = None
            setattr(instance, id_field, '')
            raise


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
        jcr_prefix = 'SC'
        # The caller's transaction covers both this counter and the new student.
        cls.objects.using(using).get_or_create(jcr_prefix=jcr_prefix)
        jcr_counter = cls.objects.using(using).select_for_update().get(pk=jcr_prefix)
        maximum = Students.objects.using(using).aggregate(value=Max('pk'))['value'] or 0
        jcr_counter.jcr_last_number = max(jcr_counter.jcr_last_number, maximum) + 1
        jcr_counter.save(using=using, update_fields=['jcr_last_number'])
        return f'{timezone.localdate():%y}-SC-{jcr_counter.jcr_last_number:04d}'


class Students(models.Model):
    class YearLevel(models.IntegerChoices):
        FIRST = 1, '1st year'
        SECOND = 2, '2nd year'
        THIRD = 3, '3rd year'
        FOURTH = 4, '4th year'

    id = models.BigAutoField(primary_key=True)
    jcr_student_id = models.CharField('student ID', db_column='jcr_student__id', max_length=20, unique=True, editable=False, blank=True)
    jcr_first_name = models.CharField('first name', max_length=100, default='')
    jcr_middle_name = models.CharField('middle name', max_length=100, blank=True, default='')
    jcr_last_name = models.CharField('last name', max_length=100, default='')
    # Legacy records may lack an age; the record form requires it on create/edit.
    jcr_age = models.PositiveSmallIntegerField('age', null=True, blank=True, validators=jcr_age_validators)
    jcr_email = models.EmailField('email', unique=True)
    jcr_year_level = models.PositiveSmallIntegerField(
        'year level', choices=YearLevel.choices, default=1,
        validators=[MinValueValidator(1), MaxValueValidator(4)],
    )
    jcr_course = models.CharField('course', max_length=80)
    jcr_address = models.TextField('address', max_length=500, default='')
    jcr_phone = models.CharField('phone number', max_length=20, blank=True, default='')

    class Meta:
        db_table = 'students'
        ordering = ['id']
        verbose_name = 'student'
        verbose_name_plural = 'students'
        constraints = [
            models.UniqueConstraint(Lower('jcr_email'), name='jcr_student_email_ci_unique'),
            models.UniqueConstraint(Lower('jcr_student_id'), name='jcr_student_id_ci_unique'),
            models.CheckConstraint(condition=models.Q(jcr_year_level__gte=1, jcr_year_level__lte=4), name='jcr_student_year_1_to_4'),
            models.CheckConstraint(condition=models.Q(jcr_age__isnull=True) | models.Q(jcr_age__gte=1, jcr_age__lte=120), name='jcr_student_age_valid'),
        ]

    def __str__(self):
        return self.full_name

    @property
    def full_name(self):
        return ' '.join(part.strip() for part in (
            self.jcr_first_name, self.jcr_middle_name, self.jcr_last_name,
        ) if part.strip())

    def save(self, *args, **kwargs):
        return save_numbered_record(self, StudentIDSequence, 'jcr_student_id', super().save, args, kwargs)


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
        maximum = Teachers.objects.using(using).aggregate(value=Max('pk'))['value'] or 0
        counter.jcr_last_number = max(counter.jcr_last_number, maximum) + 1
        teacher_id = f'T-SC-{counter.jcr_last_number:04d}'
        counter.save(using=using, update_fields=['jcr_last_number'])
        return teacher_id


class Teachers(models.Model):
    id = models.BigAutoField(primary_key=True)
    jcr_teacher_id = models.CharField('teacher ID', max_length=20, unique=True, editable=False, blank=True)
    jcr_first_name = models.CharField('first name', max_length=100, default='')
    jcr_middle_name = models.CharField('middle name', max_length=100, blank=True, default='')
    jcr_last_name = models.CharField('last name', max_length=100, default='')
    jcr_age = models.PositiveSmallIntegerField('age', validators=jcr_age_validators)
    jcr_email = models.EmailField('email', unique=True)
    jcr_department = models.CharField('department', max_length=80)
    jcr_address = models.TextField('address', max_length=500, default='')

    class Meta:
        db_table = 'teachers'
        ordering = ['id']
        verbose_name = 'teacher'
        verbose_name_plural = 'teachers'
        constraints = [
            models.UniqueConstraint(Lower('jcr_email'), name='jcr_teacher_email_ci_unique'),
            models.UniqueConstraint(Lower('jcr_teacher_id'), name='jcr_teacher_id_ci_unique'),
            models.CheckConstraint(condition=models.Q(jcr_age__gte=1, jcr_age__lte=120), name='jcr_teacher_age_valid'),
        ]

    def __str__(self):
        return self.full_name

    @property
    def full_name(self):
        return ' '.join(part.strip() for part in (
            self.jcr_first_name, self.jcr_middle_name, self.jcr_last_name,
        ) if part.strip())

    def save(self, *args, **kwargs):
        return save_numbered_record(self, TeacherIDSequence, 'jcr_teacher_id', super().save, args, kwargs)
