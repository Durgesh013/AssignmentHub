from django import forms
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from grading.models import Grade

from .models import Assignment, ValidationCriterion
from .pdf_checks import MAX_PDF_MB, check_pdf


class AssignmentForm(forms.ModelForm):
    question_pdf = forms.FileField(
        label=f'Question PDF (needed before publishing, up to {MAX_PDF_MB} MB)',
        required=False,
        max_length=255,
        validators=[check_pdf],
        widget=forms.FileInput(
            attrs={'class': 'form-control', 'accept': 'application/pdf,.pdf'}
        ),
    )
    remove_question_pdf = forms.BooleanField(
        label='Remove the current PDF',
        required=False,
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
    )

    class Meta:
        model = Assignment
        fields = [
            'teaching_assignment',
            'title',
            'question_pdf',
            'instructions',
            'deadline',
            'max_marks',
            'allow_late',
        ]
        labels = {'instructions': 'Instructions (optional)'}
        widgets = {
            'teaching_assignment': forms.Select(attrs={'class': 'form-select'}),
            'title': forms.TextInput(attrs={'class': 'form-control'}),
            'instructions': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'deadline': forms.DateTimeInput(
                format='%Y-%m-%dT%H:%M',
                attrs={'class': 'form-control', 'type': 'datetime-local'},
            ),
            'max_marks': forms.NumberInput(attrs={'class': 'form-control', 'min': 1}),
            'allow_late': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def __init__(self, *args, teacher, **kwargs):
        super().__init__(*args, **kwargs)
        self.old_pdf = self.instance.question_pdf.name
        if self.instance.is_published:
            # Moving published work to another class would confuse students.
            del self.fields['teaching_assignment']
            # Published work must keep its PDF. It can still be replaced.
            del self.fields['remove_question_pdf']
        else:
            # Teachers can only choose classes they teach.
            field = self.fields['teaching_assignment']
            field.queryset = teacher.teaching_assignments.select_related(
                'class_group', 'subject'
            )
            field.label_from_instance = lambda t: f'{t.class_group} | {t.subject}'

    def clean_deadline(self):
        deadline = self.cleaned_data['deadline']
        # An old deadline may stay as it is, so typos can still be fixed later.
        if 'deadline' in self.changed_data and deadline <= timezone.now():
            raise ValidationError('Choose a deadline in the future.')
        return deadline

    def clean_max_marks(self):
        max_marks = self.cleaned_data['max_marks']
        if self.instance.pk and Grade.objects.filter(
            submission__assignment=self.instance, marks__gt=max_marks
        ).exists():
            raise ValidationError('A student already has more marks than this.')
        return max_marks

    def save(self, commit=True):
        assignment = self.instance
        if 'question_pdf' in self.changed_data:
            assignment.question_filename = self.cleaned_data['question_pdf'].name
        elif self.cleaned_data.get('remove_question_pdf'):
            assignment.question_pdf = ''
            assignment.question_filename = ''
        super().save(commit)
        if self.old_pdf and assignment.question_pdf.name != self.old_pdf:
            # Delete the replaced file, but only once the change is safely saved.
            storage, old_pdf = assignment.question_pdf.storage, self.old_pdf
            transaction.on_commit(lambda: storage.delete(old_pdf))
        return assignment


class BaseCriterionFormSet(forms.BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors) or not self.instance.is_published:
            return
        remaining = [
            form
            for form in self.forms
            if form.cleaned_data.get('description')
            and not form.cleaned_data.get('DELETE')
        ]
        if not remaining:
            raise ValidationError('A published assignment needs at least one criterion.')


# A formset is several small forms on one page: here, one per criterion.
CriterionFormSet = forms.inlineformset_factory(
    Assignment,
    ValidationCriterion,
    formset=BaseCriterionFormSet,
    fields=['description'],
    widgets={'description': forms.TextInput(attrs={'class': 'form-control'})},
    extra=4,
    max_num=20,
    validate_max=True,
)
