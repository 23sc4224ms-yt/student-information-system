from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.db import IntegrityError, transaction

from teacher.models import Teachers

from .access import available_records, link_account, record_account
from .models import Course, Students, Subject


JCR_ADDRESS_WIDGET_ATTRS = {
    'rows': 3,
    'placeholder': 'House / street, barangay, city or municipality, province',
    'autocomplete': 'street-address',
}


def save_valid_form(form, duplicate_message):
    if not form.is_bound or not form.is_valid():
        return None
    try:
        with transaction.atomic():
            return form.save()
    except IntegrityError:
        form.add_error(None, duplicate_message)


class JCRRecordForm(forms.ModelForm):
    """Shared server-side rules for the two record directories."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['jcr_age'].required = True
        self.fields['jcr_email'].widget.attrs.update(placeholder='Enter email address', autocomplete='email')
        self.fields['jcr_email'].help_text = "Enter the person's email address. Each record must have a unique email."
        for field, placeholder, autocomplete in (
            ('jcr_first_name', 'First name', 'given-name'),
            ('jcr_middle_name', 'Middle name', 'additional-name'),
            ('jcr_last_name', 'Last name', 'family-name'),
        ):
            self.fields[field].widget.attrs.update(placeholder=placeholder, autocomplete=autocomplete)
        self.fields['jcr_age'].widget.attrs.update(min=1, max=120, placeholder='e.g. 20')
        for jcr_field in self.fields.values():
            jcr_field.widget.attrs.setdefault('class', 'form-select' if isinstance(jcr_field.widget, forms.Select) else 'form-control')

    def jcr_clean_name_part(self, field):
        value = ' '.join(self.cleaned_data[field].split())
        if value and not any(character.isalpha() for character in value):
            raise forms.ValidationError('Enter a name containing letters.')
        return value

    def clean_jcr_first_name(self):
        return self.jcr_clean_name_part('jcr_first_name')

    def clean_jcr_middle_name(self):
        return self.jcr_clean_name_part('jcr_middle_name')

    def clean_jcr_last_name(self):
        return self.jcr_clean_name_part('jcr_last_name')

    def clean_jcr_email(self):
        jcr_email = self.cleaned_data['jcr_email'].strip().lower()
        # Prevent reuse in either directory, excluding this record on edits.
        for jcr_model in (Students, Teachers):
            jcr_existing = jcr_model.objects.filter(jcr_email__iexact=jcr_email)
            if self.instance.pk and isinstance(self.instance, jcr_model):
                jcr_existing = jcr_existing.exclude(pk=self.instance.pk)
            if jcr_existing.exists():
                raise forms.ValidationError('This email address is already registered. Use a different email.')
        return jcr_email

class StudentForm(JCRRecordForm):
    jcr_course = forms.ChoiceField(label='Course')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['jcr_course'].choices = [('', 'Select a course')] + [
            (course.jcr_code, str(course)) for course in Course.objects.all()
        ]
        current = self.instance.jcr_course
        if current and current not in dict(self.fields['jcr_course'].choices):
            self.fields['jcr_course'].choices += [(current, current)]

    class Meta:
        model = Students
        fields = ['jcr_first_name', 'jcr_middle_name', 'jcr_last_name', 'jcr_age', 'jcr_email', 'jcr_year_level', 'jcr_course', 'jcr_address']
        widgets = {
            'jcr_address': forms.Textarea(attrs=JCR_ADDRESS_WIDGET_ATTRS),
        }

    def clean_jcr_course(self):
        return ' '.join(self.cleaned_data['jcr_course'].split()).upper()

    def clean_jcr_year_level(self):
        jcr_year = self.cleaned_data['jcr_year_level']
        if jcr_year not in range(1, 5):
            raise forms.ValidationError('Year level must be between 1 and 4.')
        return jcr_year


class CourseForm(forms.ModelForm):
    class Meta:
        model = Course
        fields = ['jcr_code', 'jcr_name']

    def clean_jcr_code(self):
        code = ' '.join(self.cleaned_data['jcr_code'].split()).upper()
        existing = Course.objects.filter(jcr_code__iexact=code)
        if self.instance.pk:
            existing = existing.exclude(pk=self.instance.pk)
        if existing.exists():
            raise forms.ValidationError('This course code is already registered.')
        return code

    def clean_jcr_name(self):
        return ' '.join(self.cleaned_data['jcr_name'].split())


class SubjectForm(forms.ModelForm):
    class Meta:
        model = Subject
        fields = ['jcr_name']

    def clean_jcr_name(self):
        name = ' '.join(self.cleaned_data['jcr_name'].split())
        existing = Subject.objects.filter(jcr_name__iexact=name)
        if self.instance.pk:
            existing = existing.exclude(pk=self.instance.pk)
        if existing.exists():
            raise forms.ValidationError('This subject is already registered.')
        return name


class CampusAuthenticationForm(AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].widget.attrs.update(
            placeholder='Enter your username', autocomplete='username',
            autocorrect='off', autocapitalize='none', spellcheck='false',
        )
        self.fields['password'].widget.attrs.update(placeholder='Enter your password', autocomplete='current-password')

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        from .access import campus_role
        if campus_role(user) is None:
            raise forms.ValidationError(
                'This account has no campus access. Contact your campus administrator.',
                code='no_campus_access',
            )


class JCRRecordChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        jcr_id = obj.jcr_student_id if isinstance(obj, Students) else obj.jcr_teacher_id
        return f'{jcr_id} | {obj.full_name}'


class AccountCreationForm(UserCreationForm):
    role = forms.ChoiceField(choices=[('student', 'Student'), ('teacher', 'Teacher')])
    student = JCRRecordChoiceField(queryset=Students.objects.none(), required=False, help_text='Select a record when creating a student account.')
    teacher = JCRRecordChoiceField(queryset=Teachers.objects.none(), required=False, help_text='Select a record when creating a teacher account.')

    class Meta(UserCreationForm.Meta):
        model = get_user_model()
        fields = ['username', 'role', 'student', 'teacher', 'password1', 'password2']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['student'].queryset = available_records(Students)
        self.fields['teacher'].queryset = available_records(Teachers)
        self.fields['password1'].help_text = 'Use at least 8 characters; avoid common, all-numeric, or personal passwords.'

    def clean_username(self):
        username = super().clean_username()
        if get_user_model().objects.filter(username__iexact=username).exists():
            raise forms.ValidationError('This username is already registered.')
        return username

    def save(self, commit=True):
        user = super().save(commit=False)
        if not commit:
            return user
        role = self.cleaned_data['role']
        selected = self.cleaned_data[role]
        with transaction.atomic():
            record = type(selected).objects.select_for_update().get(pk=selected.pk)
            if record_account(record):
                self.add_error(role, 'This record already has a sign-in account.')
                return None
            user.email = record.jcr_email
            user.save()
            self.save_m2m()
            link_account(record, user)
            return user

    def clean(self):
        data = super().clean()
        role = data.get('role')
        if role in ('student', 'teacher'):
            if not data.get(role):
                self.add_error(role, f'Select the {role} record for this account.')
            other_role = 'teacher' if role == 'student' else 'student'
            if data.get(other_role):
                self.add_error(other_role, 'Choose only the record that matches the selected role.')
        return data
