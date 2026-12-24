from django.contrib import messages
from django.db import transaction
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import cache_control
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from accounts.models import User
from grading.models import Grade
from grading.services import class_rows
from submissions import services
from submissions.forms import DisputeForm, UploadForm

from .forms import AssignmentForm, CriterionFormSet
from .models import Assignment

# get_object_or_404 searches only what this person may see. Someone else's
# assignment gives "404 Not Found", even if they type its address.


@role_required(User.Role.TEACHER)
def create_assignment(request):
    return edit_form(request, Assignment())


@role_required(User.Role.TEACHER)
def edit_assignment(request, pk):
    assignment = get_object_or_404(Assignment.objects.for_teacher(request.user), pk=pk)
    return edit_form(request, assignment)


def edit_form(request, assignment):
    """Show and save the form used for both new and existing assignments."""
    data, files = None, None
    if request.method == 'POST':
        data, files = request.POST, request.FILES
    is_new = assignment.pk is None
    form = AssignmentForm(data, files, instance=assignment, teacher=request.user)
    criteria = CriterionFormSet(data, instance=assignment)
    # Check both, so the teacher sees every mistake at once.
    if data is not None and all([form.is_valid(), criteria.is_valid()]):
        with transaction.atomic():  # save everything or nothing
            form.save()
            criteria.save()
        messages.success(request, 'Draft saved.' if is_new else 'Changes saved.')
        return redirect('teacher_assignment', pk=assignment.pk)
    return render(
        request,
        'assignments/form.html',
        {'form': form, 'criteria': criteria, 'is_new': is_new},
    )


@role_required(User.Role.TEACHER)
def teacher_assignment(request, pk):
    assignment = get_object_or_404(Assignment.objects.for_teacher(request.user), pk=pk)
    rows = class_rows(assignment) if assignment.is_published else []
    return render(
        request, 'assignments/teacher_detail.html', {'assignment': assignment, 'rows': rows}
    )


@cache_control(private=True, no_store=True)
def question_file(request, pk):
    """Send the question PDF to people who may see the assignment."""
    if request.user.role == User.Role.TEACHER:
        allowed = Assignment.objects.for_teacher(request.user)
    else:
        allowed = Assignment.objects.for_student(request.user)
    assignment = get_object_or_404(allowed, pk=pk)
    if not assignment.question_pdf:
        raise Http404
    return FileResponse(
        assignment.question_pdf.open('rb'),
        filename=assignment.question_filename,
        content_type='application/pdf',
    )


@require_POST
@role_required(User.Role.TEACHER)
def publish_assignment(request, pk):
    assignment = get_object_or_404(Assignment.objects.for_teacher(request.user), pk=pk)
    problems = [] if assignment.is_published else assignment.publish_problems()
    if problems:
        for problem in problems:
            messages.error(request, problem)
    elif not assignment.is_published:
        assignment.is_published = True
        assignment.save(update_fields=['is_published'])
        messages.success(request, 'Published. Students in this class can now see it.')
    return redirect('teacher_assignment', pk=pk)


@role_required(User.Role.STUDENT)
def student_assignment(request, pk):
    assignment = get_object_or_404(Assignment.objects.for_student(request.user), pk=pk)
    submissions = list(assignment.submissions.filter(student=request.user).with_history())
    form = UploadForm()
    if request.method == 'POST':
        form = UploadForm(request.POST, request.FILES)
        if form.is_valid():
            try:
                submission = services.submit(
                    assignment, request.user, form.cleaned_data['pdf']
                )
            except services.ActionNotAllowed as error:
                messages.error(request, str(error))
            else:
                messages.success(
                    request,
                    f'Your PDF was uploaded. Status: {submission.get_status_display()}.',
                )
            return redirect('student_assignment', pk=pk)
    latest = submissions[0] if submissions else None
    return render(
        request,
        'assignments/student_detail.html',
        {
            'assignment': assignment,
            'submissions': submissions,
            'form': form,
            'block_reason': services.upload_block_reason(assignment, latest),
            'latest': latest,
            'grade': Grade.objects.visible_to(request.user)
            .filter(submission__assignment=assignment)
            .first(),
            'upload_is_late': timezone.now()
            > services.upload_deadline(assignment, latest),
            'can_dispute': latest is not None and services.can_dispute(latest),
            'dispute_form': DisputeForm(),
        },
    )
