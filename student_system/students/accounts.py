"""Record account links stored in Django's existing authentication groups.

Each private group identifies a record by its immutable database primary key.
This preserves account ownership without adding columns or tables to the schema.
"""

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import models
from django.db.models.functions import Cast, Concat
from django.db.models.signals import post_delete
from django.dispatch import receiver

from .models import Students, Teachers


def record_group_name(record):
    role = 'student' if isinstance(record, Students) else 'teacher'
    return f'sis:{role}:{record.pk}'


def record_account(record):
    return get_user_model().objects.filter(groups__name=record_group_name(record)).first()


def link_account(record, user):
    # Callers lock the record in a transaction before checking/assigning its link.
    group, _ = Group.objects.get_or_create(name=record_group_name(record))
    group.user_set.add(user)


def account_record(user, role):
    if not user.is_authenticated:
        return None
    prefix = f'sis:{role}:'
    ids = [name[len(prefix):] for name in user.groups.values_list('name', flat=True)
           if name.startswith(prefix) and name[len(prefix):].isdigit()]
    model = Students if role == 'student' else Teachers
    return model.objects.filter(pk__in=ids).first() if ids else None


def available_records(model):
    role = 'student' if model is Students else 'teacher'
    return model.objects.annotate(account_group=Concat(
        models.Value(f'sis:{role}:'), Cast('pk', models.CharField()),
    )).exclude(account_group__in=Group.objects.filter(
        user__isnull=False,
    ).values('name'))


@receiver(post_delete, sender=Students)
@receiver(post_delete, sender=Teachers)
def remove_record_account_link(sender, instance, using, **kwargs):
    Group.objects.using(using).filter(name=record_group_name(instance)).delete()
