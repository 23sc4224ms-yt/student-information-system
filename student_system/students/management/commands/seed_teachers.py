from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email
from django.db import transaction
from django.utils.text import slugify

from students.forms import TeacherForm
from students.models import Teachers


class Command(BaseCommand):
    help = 'Add the predefined teacher records with name-based emails. Existing records are never replaced; mailboxes are not created.'

    def add_arguments(self, parser):
        parser.add_argument('--email-domain', required=True, help='Domain for the name-based email addresses.')

    @transaction.atomic
    def handle(self, *args, **options):
        domain = options['email_domain'].strip().lower()
        try:
            validate_email(f'directory@{domain}')
        except ValidationError as error:
            raise CommandError('Enter a valid email domain.') from error
        jcr_samples = [
            ('Maria Santos', 34, 'Information Technology', 'Quezon City, Metro Manila'),
            ('Juan Reyes', 41, 'Business Administration', 'Makati City, Metro Manila'),
            ('Ana Cruz', 29, 'Hospitality Management', 'Pasig City, Metro Manila'),
            ('Paolo Garcia', 38, 'Information Technology', 'Taguig City, Metro Manila'),
            ('Sofia Mendoza', 32, 'General Education', 'Manila, Metro Manila'),
            ('Carlo Ramos', 45, 'Accountancy', 'Mandaluyong City, Metro Manila'),
            ('Isabel Torres', 30, 'Office Administration', 'San Juan City, Metro Manila'),
            ('Miguel Flores', 36, 'Information Technology', 'Marikina City, Metro Manila'),
            ('Elena Navarro', 39, 'General Education', 'Paranaque City, Metro Manila'),
            ('Rafael Aquino', 43, 'Business Administration', 'Las Pinas City, Metro Manila'),
            ('Camille Dela Cruz', 28, 'Hospitality Management', 'Muntinlupa City, Metro Manila'),
            ('Gabriel Lim', 35, 'Information Technology', 'Caloocan City, Metro Manila'),
        ]
        jcr_created = 0
        for jcr_name, jcr_age, jcr_department, jcr_address in jcr_samples:
            first, _, last = jcr_name.rpartition(' ')
            if Teachers.objects.filter(jcr_first_name__iexact=first, jcr_last_name__iexact=last).exists():
                continue
            email = f'{slugify(jcr_name).replace("-", "")}@{domain}'
            jcr_form = TeacherForm(data={
                'jcr_first_name': first, 'jcr_middle_name': '', 'jcr_last_name': last, 'jcr_age': jcr_age,
                'jcr_email': email,
                'jcr_department': jcr_department, 'jcr_address': jcr_address,
            })
            if jcr_form.is_valid():
                jcr_form.save()
                jcr_created += 1
            else:
                self.stderr.write(f'Skipped {jcr_name}: {jcr_form.errors.as_text()}')
        self.stdout.write(self.style.SUCCESS(f'Added {jcr_created} teacher records.'))
