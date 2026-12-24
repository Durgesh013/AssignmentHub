from django.shortcuts import redirect, render

from academics.models import TeachingAssignment
from assignments.models import Assignment
from notifications.services import current_notices
from submissions.models import Submission

from .decorators import role_required
from .models import User

DASHBOARDS = {
    User.Role.STUDENT: 'student_dashboard',
    User.Role.TEACHER: 'teacher_dashboard',
    User.Role.ADMIN: 'admin_dashboard',
}


def dashboard(request):
    """Send each person to the dashboard for their role."""
    return redirect(DASHBOARDS[request.user.role])


@role_required(User.Role.STUDENT)
def student_dashboard(request):
    subjects = TeachingAssignment.objects.filter(
        class_group__enrollments__student=request.user
    ).select_related('class_group', 'subject', 'teacher')
    assignments = Assignment.objects.for_student(request.user).select_related(
        'teaching_assignment__class_group', 'teaching_assignment__subject'
    )
    # Find the newest attempt for each assignment. Going from oldest to newest,
    # each later attempt replaces the earlier one.
    latest = {
        submission.assignment_id: submission
        for submission in request.user.submissions.order_by('attempt_number')
    }
    for assignment in assignments:
        assignment.latest_submission = latest.get(assignment.pk)
    return render(
        request,
        'accounts/student_dashboard.html',
        {
            'subjects': subjects,
            'assignments': assignments,
            'notices': current_notices(request.user, assignments),
        },
    )


@role_required(User.Role.TEACHER)
def teacher_dashboard(request):
    classes = request.user.teaching_assignments.select_related('class_group', 'subject')
    assignments = Assignment.objects.for_teacher(request.user).select_related(
        'teaching_assignment__class_group', 'teaching_assignment__subject'
    )
    return render(
        request,
        'accounts/teacher_dashboard.html',
        {
            'classes': classes,
            'assignments': assignments,
            'waiting_count': Submission.objects.waiting_for(request.user).count(),
        },
    )


@role_required(User.Role.ADMIN)
def admin_dashboard(request):
    return render(request, 'accounts/admin_dashboard.html')
