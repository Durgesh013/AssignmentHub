import csv

from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.text import slugify
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from accounts.models import User
from assignments.models import Assignment
from submissions.models import Submission
from submissions.services import ActionNotAllowed

from . import services
from .forms import GradeForm
from .models import Grade


@role_required(User.Role.TEACHER)
def grade_submission(request, pk):
    submission = get_object_or_404(
        Submission.objects.for_teacher(request.user).select_related(
            'assignment', 'student'
        ),
        pk=pk,
    )
    if submission.status != Submission.Status.SUBMITTED:
        messages.error(request, 'Only officially submitted work can be marked.')
        return redirect('review_submission', pk=pk)

    grade = Grade.objects.filter(submission=submission).first()
    was_published = grade is not None and grade.is_published
    form = GradeForm(
        request.POST or None, instance=grade, max_marks=submission.assignment.max_marks
    )
    if request.method == 'POST' and form.is_valid():
        publish = 'publish' in request.POST
        try:
            services.save_grade(submission, request.user, publish=publish, **form.cleaned_data)
        except ActionNotAllowed as error:
            messages.error(request, str(error))
        else:
            seen = 'The student can see them.' if publish else 'They are hidden from the student.'
            messages.success(request, f'Marks saved. {seen}')
        return redirect('teacher_assignment', pk=submission.assignment_id)
    return render(
        request,
        'grading/grade.html',
        {'submission': submission, 'form': form, 'was_published': was_published},
    )


@require_POST
@role_required(User.Role.TEACHER)
def publish_marks(request, pk):
    assignment = get_object_or_404(Assignment.objects.for_teacher(request.user), pk=pk)
    count = services.publish_all(assignment)
    messages.success(request, f'Published marks for {count} student(s).')
    return redirect('teacher_assignment', pk=pk)


@role_required(User.Role.STUDENT)
def student_marks(request):
    grades = (
        Grade.objects.visible_to(request.user)
        .select_related('submission__assignment__teaching_assignment__subject')
        .order_by('-submission__assignment__deadline')
    )
    return render(request, 'grading/student_marks.html', {'grades': grades})


def safe_cell(text):
    """Stop Excel from running text such as "=1+1" as a formula."""
    if text.lstrip().startswith(('=', '+', '-', '@')) or text.startswith(('\t', '\r', '\n')):
        return "'" + text
    return text


@role_required(User.Role.TEACHER)
def export_marks(request, pk):
    """Download one row per student, including those without marks."""
    assignment = get_object_or_404(Assignment.objects.for_teacher(request.user), pk=pk)
    filename = f'{slugify(assignment.title) or "assignment"}-marks.csv'
    response = HttpResponse(
        content_type='text/csv; charset=utf-8',
        headers={'Content-Disposition': f'attachment; filename="{filename}"'},
    )
    response.write('\ufeff')  # helps Excel read names in every language
    writer = csv.writer(response)
    writer.writerow(
        ['Username', 'First name', 'Last name', 'Status', 'Late', 'Marks',
         'Maximum marks', 'Published', 'Feedback']
    )
    for row in services.class_rows(assignment):
        student, submission, grade = row['student'], row['submission'], row['grade']
        writer.writerow(
            [
                safe_cell(student.username),
                safe_cell(student.first_name),
                safe_cell(student.last_name),
                submission.get_status_display() if submission else 'Not uploaded',
                ('Yes' if submission.is_late else 'No') if submission else '',
                grade.marks if grade else '',
                assignment.max_marks,
                ('Yes' if grade.is_published else 'No') if grade else '',
                safe_cell(grade.feedback) if grade else '',
            ]
        )
    return response
