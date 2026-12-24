from django import forms
from django.utils import timezone

from assignments.pdf_checks import MAX_PDF_MB, check_pdf

from .models import ReviewDecision


class UploadForm(forms.Form):
    pdf = forms.FileField(
        label=f'Your PDF (up to {MAX_PDF_MB} MB)',
        max_length=255,
        validators=[check_pdf],
        widget=forms.FileInput(
            attrs={'class': 'form-control', 'accept': 'application/pdf,.pdf'}
        ),
    )


class ReviewForm(forms.Form):
    """One form with two buttons: accept or return."""

    action = forms.ChoiceField(choices=ReviewDecision.Action)
    reason = forms.CharField(
        label='Message to the student (needed when returning work)',
        required=False,
        max_length=2000,
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
    )
    resubmit_by = forms.DateTimeField(
        label='Resubmit by (optional, only used when returning work)',
        required=False,
        widget=forms.DateTimeInput(
            format='%Y-%m-%dT%H:%M',
            attrs={'class': 'form-control', 'type': 'datetime-local'},
        ),
    )

    def clean(self):
        data = super().clean()
        if data.get('action') == ReviewDecision.Action.RETURN:
            if not data.get('reason') and 'reason' not in self.errors:
                self.add_error('reason', 'Tell the student why you are returning this.')
            resubmit_by = data.get('resubmit_by')
            if resubmit_by and resubmit_by <= timezone.now():
                self.add_error('resubmit_by', 'Choose a time in the future.')
        return data


class DisputeForm(forms.Form):
    message = forms.CharField(
        label='Why do you think this decision is wrong?',
        max_length=1000,
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
    )
