from django.shortcuts import redirect, render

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
    return render(request, 'accounts/student_dashboard.html')


@role_required(User.Role.TEACHER)
def teacher_dashboard(request):
    return render(request, 'accounts/teacher_dashboard.html')


@role_required(User.Role.ADMIN)
def admin_dashboard(request):
    return render(request, 'accounts/admin_dashboard.html')
