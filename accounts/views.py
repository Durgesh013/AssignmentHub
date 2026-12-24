from django.shortcuts import redirect, render

from academics.models import TeachingAssignment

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
    return render(request, 'accounts/student_dashboard.html', {'subjects': subjects})


@role_required(User.Role.TEACHER)
def teacher_dashboard(request):
    classes = request.user.teaching_assignments.select_related('class_group', 'subject')
    return render(request, 'accounts/teacher_dashboard.html', {'classes': classes})


@role_required(User.Role.ADMIN)
def admin_dashboard(request):
    return render(request, 'accounts/admin_dashboard.html')
