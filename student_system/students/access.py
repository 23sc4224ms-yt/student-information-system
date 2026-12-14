from functools import wraps

from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied
from django.db import models
from django.db.models.functions import Cast, Concat
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.views.decorators.http import require_http_methods

from teacher.models import Teachers

from .models import Students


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


def populate_account_records(accounts):
    """Load each page's linked profiles together, using prefetched groups."""
    accounts = list(accounts)
    links = {'student': {}, 'teacher': {}}
    for account in accounts:
        for group in account.groups.all():
            parts = group.name.split(':')
            if len(parts) == 3 and parts[0] == 'sis' and parts[1] in links and parts[2].isdigit():
                links[parts[1]].setdefault(account.pk, []).append(int(parts[2]))
    for role, model in (('student', Students), ('teacher', Teachers)):
        ids = {pk for account_ids in links[role].values() for pk in account_ids}
        records = model.objects.in_bulk(ids)
        for account in accounts:
            matches = (records[pk] for pk in sorted(links[role].get(account.pk, [])) if pk in records)
            setattr(account, f'jcr_{role}', next(matches, None))


@receiver(post_delete, sender=Students)
@receiver(post_delete, sender=Teachers)
def remove_record_account_link(sender, instance, using, **kwargs):
    Group.objects.using(using).filter(name=record_group_name(instance)).delete()


def campus_role(user):
    if not user.is_authenticated or not user.is_active:
        return None
    if user.is_staff or user.is_superuser:
        return 'admin'
    if account_record(user, 'teacher'):
        return 'teacher'
    if account_record(user, 'student'):
        return 'student'
    return None


def campus_required(*roles, methods=('GET', 'HEAD')):
    def decorator(view):
        checked_view = require_http_methods(methods)(view)
        @login_required
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            if campus_role(request.user) not in roles:
                raise PermissionDenied('Your account does not have access to this page.')
            return checked_view(request, *args, **kwargs)
        return wrapped
    return decorator


def campus_access(request):
    role = campus_role(request.user)
    return {
        'campus_role': role,
        'can_manage_students': role in ('admin', 'teacher'),
        'is_campus_admin': role == 'admin',
    }
