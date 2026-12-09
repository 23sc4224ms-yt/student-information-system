from django import forms

from students.forms import JCR_ADDRESS_WIDGET_ATTRS, JCRRecordForm
from students.models import Teachers


class TeacherForm(JCRRecordForm):
    class Meta:
        model = Teachers
        fields = ['jcr_first_name', 'jcr_middle_name', 'jcr_last_name', 'jcr_age', 'jcr_email', 'jcr_department', 'jcr_address']
        widgets = {
            'jcr_department': forms.TextInput(attrs={'placeholder': 'e.g. Information Technology'}),
            'jcr_address': forms.Textarea(attrs=JCR_ADDRESS_WIDGET_ATTRS),
        }

    def clean_jcr_department(self):
        return ' '.join(self.cleaned_data['jcr_department'].split())
