from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Max
from django.db.models.functions import Lower

from students.models import save_numbered_record


jcr_age_validators = [MinValueValidator(1), MaxValueValidator(120)]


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
