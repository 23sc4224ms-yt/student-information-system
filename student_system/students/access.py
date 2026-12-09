from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

from .accounts import account_record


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


def campus_required(*roles):
    def decorator(view):
        @login_required
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            if campus_role(request.user) not in roles:
                raise PermissionDenied('Your account does not have access to this page.')
            return view(request, *args, **kwargs)
        return wrapped
    return decorator


def campus_access(request):
    role = campus_role(request.user)
    return {
        'campus_role': role,
        'can_manage_students': role in ('admin', 'teacher'),
        'is_campus_admin': role == 'admin',
    }
