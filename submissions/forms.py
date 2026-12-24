from django import forms
from django.core.exceptions import ValidationError
from pypdf import PdfReader

MAX_PDF_MB = 10


def check_pdf(upload):
    """Basic file checks. These are ordinary code, not AI."""
    if not upload.name.lower().endswith('.pdf'):
        raise ValidationError('Please upload a PDF file.')
    if upload.size > MAX_PDF_MB * 1024 * 1024:
        raise ValidationError(f'The file is too big. The limit is {MAX_PDF_MB} MB.')

    # The name alone proves nothing, so look inside the file as well.
    unreadable = ValidationError('This file is not a readable PDF. Try exporting it again.')
    if upload.read(5) != b'%PDF-':
        raise unreadable
    upload.seek(0)
    try:
        reader = PdfReader(upload)
        encrypted = reader.is_encrypted
        page_count = 0 if encrypted else len(reader.pages)
    except Exception as error:  # damaged files can fail in many different ways
        raise unreadable from error
    finally:
        upload.seek(0)  # go back to the start so the whole file gets saved
    if encrypted:
        raise ValidationError('This PDF is locked. Remove its password and try again.')
    if page_count == 0:
        raise ValidationError('This PDF has no pages.')


class UploadForm(forms.Form):
    pdf = forms.FileField(
        label=f'Your PDF (up to {MAX_PDF_MB} MB)',
        max_length=255,
        validators=[check_pdf],
        widget=forms.FileInput(
            attrs={'class': 'form-control', 'accept': 'application/pdf,.pdf'}
        ),
    )
