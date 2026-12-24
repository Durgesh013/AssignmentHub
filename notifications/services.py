import logging
from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format

from accounts.models import User
from assignments.models import Assignment
from submissions.models import Submission
from submissions.services import upload_deadline

from .models import Notification

logger = logging.getLogger(__name__)

DAY = timedelta(hours=24)
THREE_DAYS = timedelta(hours=72)


def needs_upload(latest):
    """True if the student has uploaded nothing, or their work was returned."""
    return latest is None or latest.status == Submission.Status.RETURNED


def students_to_remind(now):
    """Yield (student, assignment, due time) for everything due within 3 days."""
    soon = (now, now + THREE_DAYS)
    assignments = Assignment.objects.filter(
        Q(deadline__range=soon) | Q(submissions__decisions__resubmit_by__range=soon),
        is_published=True,
    ).distinct()
    for assignment in assignments:
        latest = {
            submission.student_id: submission
            for submission in assignment.submissions.order_by('attempt_number')
        }
        students = User.objects.filter(
            enrollments__class_group=assignment.teaching_assignment.class_group,
            is_active=True,
        )
        for student in students:
            submission = latest.get(student.pk)
            due_at = upload_deadline(assignment, submission)
            if needs_upload(submission) and now < due_at <= now + THREE_DAYS:
                yield student, assignment, due_at


def send_reminders(now=None):
    """Create reminders and email them. Returns (created, emailed, failed)."""
    now = now or timezone.now()
    created_count = emailed = failed = 0
    for student, assignment, due_at in students_to_remind(now):
        Kind = Notification.Kind
        kind = Kind.DUE_24_HOURS if due_at - now <= DAY else Kind.DUE_72_HOURS
        due_text = date_format(timezone.localtime(due_at), 'D j M Y, g:i A')
        notice, created = Notification.objects.get_or_create(
            user=student,
            assignment=assignment,
            kind=kind,
            due_at=due_at,
            defaults={'message': f'"{assignment.title}" is due on {due_text}.'},
        )
        created_count += created
        # If an earlier email failed, emailed_at is still empty, so try again.
        if student.email and notice.emailed_at is None:
            if send_email(notice):
                emailed += 1
            else:
                failed += 1
    return created_count, emailed, failed


def send_email(notice):
    link = settings.SITE_URL + reverse('student_assignment', args=[notice.assignment_id])
    # A subject must be one line, so squash any line breaks in the title.
    title = ' '.join(notice.assignment.title.split())
    name = notice.user.first_name or notice.user.username
    try:
        send_mail(
            subject=f'Reminder: {title}',
            message=f'Hello {name},\n\n{notice.message}\n\nUpload your work here:\n{link}\n',
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[notice.user.email],
        )
    except Exception:  # one bad address must not stop everyone else's reminders
        logger.exception('Reminder email failed for notification %s', notice.pk)
        return False
    notice.emailed_at = timezone.now()
    notice.save(update_fields=['emailed_at'])
    return True


def current_notices(student, assignments):
    """Unread reminders that are still true, at most one per assignment.

    Hides a reminder once the work is uploaded, or the deadline passes or moves.
    Each assignment must already have its "latest_submission" set.
    """
    now = timezone.now()
    unread = {}
    for notice in student.notifications.filter(is_read=False, due_at__gt=now):
        unread.setdefault(notice.assignment_id, notice)  # keeps the newest
    return [
        unread[assignment.pk]
        for assignment in assignments
        if assignment.pk in unread
        and needs_upload(assignment.latest_submission)
        and unread[assignment.pk].due_at
        == upload_deadline(assignment, assignment.latest_submission)
    ]
