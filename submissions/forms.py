from django import forms

from assignments.pdf_checks import MAX_PDF_MB, check_pdf


class UploadForm(forms.Form):
    pdf = forms.FileField(
        label=f'Your PDF (up to {MAX_PDF_MB} MB)',
        max_length=255,
        validators=[check_pdf],
        widget=forms.FileInput(
            attrs={'class': 'form-control', 'accept': 'application/pdf,.pdf'}
        ),
    )
