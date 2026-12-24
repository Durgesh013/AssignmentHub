from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone

from .models import Assignment, ValidationCriterion


class AssignmentForm(forms.ModelForm):
    class Meta:
        model = Assignment
        fields = [
            'teaching_assignment',
            'title',
            'instructions',
            'deadline',
            'max_marks',
            'allow_late',
        ]
        widgets = {
            'teaching_assignment': forms.Select(attrs={'class': 'form-select'}),
            'title': forms.TextInput(attrs={'class': 'form-control'}),
            'instructions': forms.Textarea(attrs={'class': 'form-control', 'rows': 6}),
            'deadline': forms.DateTimeInput(
                format='%Y-%m-%dT%H:%M',
                attrs={'class': 'form-control', 'type': 'datetime-local'},
            ),
            'max_marks': forms.NumberInput(attrs={'class': 'form-control', 'min': 1}),
            'allow_late': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def __init__(self, *args, teacher, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.is_published:
            # Moving published work to another class would confuse students.
            del self.fields['teaching_assignment']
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
