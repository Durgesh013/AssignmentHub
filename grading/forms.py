from django import forms

from .models import Grade


class GradeForm(forms.ModelForm):
    class Meta:
        model = Grade
        fields = ['marks', 'feedback']
        widgets = {
            'marks': forms.NumberInput(attrs={'class': 'form-control', 'min': 0}),
            'feedback': forms.Textarea(attrs={'class': 'form-control', 'rows': 5}),
        }
        labels = {'feedback': 'Feedback (optional)'}

    def __init__(self, *args, max_marks, **kwargs):
        super().__init__(*args, **kwargs)
        self.max_marks = max_marks
        self.fields['marks'].label = f'Marks (out of {max_marks})'
        self.fields['marks'].widget.attrs['max'] = max_marks

    def clean_marks(self):
        marks = self.cleaned_data['marks']
        if marks > self.max_marks:
            raise forms.ValidationError(f'The maximum is {self.max_marks}.')
        return marks
