from django.db.models import Q
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.cache import cache_control

from .models import Submission


@cache_control(private=True, no_store=True)
def submission_file(request, pk):
    """Send a PDF, but only to its student or the assignment's teacher."""
    allowed = Submission.objects.filter(
        Q(student=request.user)
        | Q(assignment__teaching_assignment__teacher=request.user)
    )
    submission = get_object_or_404(allowed, pk=pk)
    return FileResponse(
        submission.pdf.open('rb'),
        filename=submission.original_filename,
        content_type='application/pdf',
    )
