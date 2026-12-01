from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email
from django.db import transaction
from django.utils.text import slugify

from students.forms import TeacherForm
from students.models import Subject, Teachers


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
            ('Maria Santos', 34, 'Information Technology', 'Web Development'),
            ('Juan Reyes', 41, 'Business Administration', 'Business Management'),
            ('Ana Cruz', 29, 'Hospitality Management', 'Food and Beverage Service'),
            ('Paolo Garcia', 38, 'Information Technology', 'Database Management'),
            ('Sofia Mendoza', 32, 'General Education', 'Mathematics'),
            ('Carlo Ramos', 45, 'Accountancy', 'Financial Accounting'),
            ('Isabel Torres', 30, 'Office Administration', 'Office Management'),
            ('Miguel Flores', 36, 'Information Technology', 'Web Development'),
            ('Elena Navarro', 39, 'General Education', 'Communication'),
            ('Rafael Aquino', 43, 'Business Administration', 'Business Management'),
            ('Camille Dela Cruz', 28, 'Hospitality Management', 'Tourism Management'),
            ('Gabriel Lim', 35, 'Information Technology', 'Programming'),
        ]
        jcr_created = 0
        for jcr_name, jcr_age, jcr_department, jcr_subject in jcr_samples:
            if Teachers.objects.filter(jcr_name__iexact=jcr_name).exists():
                continue
            email = f'{slugify(jcr_name).replace("-", "")}@{domain}'
            first, _, last = jcr_name.rpartition(' ')
            Subject.objects.get_or_create(jcr_name=jcr_subject)
            jcr_form = TeacherForm(data={
                'jcr_first_name': first, 'jcr_middle_name': '', 'jcr_last_name': last, 'jcr_age': jcr_age,
                'jcr_email': email,
                'jcr_department': jcr_department, 'jcr_subject': jcr_subject,
            })
            if jcr_form.is_valid():
                jcr_form.save()
                jcr_created += 1
            else:
                self.stderr.write(f'Skipped {jcr_name}: {jcr_form.errors.as_text()}')
        self.stdout.write(self.style.SUCCESS(f'Added {jcr_created} teacher records.'))
