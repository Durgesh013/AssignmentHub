from django.contrib import messages
from django.db.models import Q
from django.http import FileResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import cache_control
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from accounts.models import User

from . import services
from .forms import DisputeForm, ReviewForm
from .models import ReviewDecision, Submission


@xframe_options_sameorigin  # lets our own review page show the PDF inside it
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


@role_required(User.Role.TEACHER)
def review_queue(request):
    waiting = Submission.objects.waiting_for(request.user).select_related(
        'student', 'assignment__teaching_assignment__class_group'
    )
    return render(request, 'submissions/review_queue.html', {'waiting': waiting})


@role_required(User.Role.TEACHER)
def review_submission(request, pk):
    submission = get_object_or_404(
        Submission.objects.for_teacher(request.user).with_history(), pk=pk
    )
    form = ReviewForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        data = form.cleaned_data
        try:
            if data['action'] == ReviewDecision.Action.ACCEPT:
                services.accept(submission, request.user, data['reason'])
            else:
                services.return_work(
                    submission, request.user, data['reason'], data['resubmit_by']
                )
        except services.ActionNotAllowed as error:
            messages.error(request, str(error))
        else:
            messages.success(request, f'Saved: {submission.get_status_display()}.')
        return redirect('review_submission', pk=pk)
    return render(
        request, 'submissions/review.html', {'submission': submission, 'form': form}
    )


@require_POST
@role_required(User.Role.STUDENT)
def dispute_submission(request, pk):
    submission = get_object_or_404(request.user.submissions, pk=pk)
    form = DisputeForm(request.POST)
    if not form.is_valid():
        messages.error(request, 'Write a message of up to 1000 characters.')
    else:
        try:
            services.dispute(submission, form.cleaned_data['message'])
        except services.ActionNotAllowed as error:
            messages.error(request, str(error))
        else:
            messages.success(request, 'Sent. A teacher will look at your work again.')
    return redirect('student_assignment', pk=submission.assignment_id)
