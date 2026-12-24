from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from accounts.models import User


@require_POST
@role_required(User.Role.STUDENT)
def dismiss_notice(request, pk):
    notice = get_object_or_404(request.user.notifications, pk=pk)
    # Also hide older reminders for the same assignment and deadline.
    request.user.notifications.filter(
        assignment=notice.assignment_id, due_at=notice.due_at
    ).update(is_read=True)
    return redirect('student_dashboard')
