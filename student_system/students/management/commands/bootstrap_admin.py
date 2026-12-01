import os

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction


class Command(BaseCommand):
    help = 'Create the initial hosted administrator from environment variables without resetting existing accounts.'

    @transaction.atomic
    def handle(self, *args, **options):
        username = os.environ.get('DJANGO_SUPERUSER_USERNAME', 'campus_admin').strip()
        if not username:
            raise CommandError('Set DJANGO_SUPERUSER_USERNAME.')
        User = get_user_model()
        existing = User.objects.filter(username__iexact=username).first()
        if existing:
            if not (existing.is_active and existing.is_staff and existing.is_superuser):
                raise CommandError('The bootstrap username belongs to an account that is not an active superuser.')
            self.stdout.write('Administrator already exists; password unchanged.')
            return
        password = os.environ.get('DJANGO_SUPERUSER_PASSWORD', '')
        if not password:
            raise CommandError('Set DJANGO_SUPERUSER_PASSWORD for the initial administrator.')
        email = os.environ.get('DJANGO_SUPERUSER_EMAIL', '')
        user = User(username=username, email=email)
        try:
            validate_password(password, user=user)
        except ValidationError as error:
            raise CommandError('; '.join(error.messages)) from error
        User.objects.create_superuser(username=username, email=email, password=password)
        self.stdout.write(self.style.SUCCESS('Initial administrator created.'))
