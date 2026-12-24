"""The rules for submissions. Only this file may change a submission's status."""

from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import Submission


class SubmissionNotAllowed(Exception):
    """The student may not upload right now. The message says why."""


def upload_block_reason(assignment, latest):
    """Return why a student cannot upload, or None if they can.

    "latest" is the student's newest attempt, or None if there is none.
    """
    if latest and latest.status != Submission.Status.RETURNED:
        return 'You have already uploaded your work for this assignment.'
    if assignment.is_past_deadline and not assignment.allow_late:
        return 'The deadline has passed and late submissions are not allowed.'
    return None


def submit(assignment, student, pdf):
    """Save a new attempt. The form must already have checked the PDF."""
    latest = assignment.submissions.filter(student=student).first()
    reason = upload_block_reason(assignment, latest)
    if reason:
        raise SubmissionNotAllowed(reason)

    now = timezone.now()
    submission = Submission(
        assignment=assignment,
        student=student,
        attempt_number=latest.attempt_number + 1 if latest else 1,
        pdf=pdf,
        original_filename=pdf.name,
        uploaded_at=now,
        is_late=now > assignment.deadline,
    )
    try:
        with transaction.atomic():
            submission.save()
    except IntegrityError:
        # A double click can send the same upload twice. The database keeps the
        # first one, and we delete the second one's leftover file.
        submission.pdf.delete(save=False)
        raise SubmissionNotAllowed(
            'You have already uploaded your work for this assignment.'
        )
    return submission
