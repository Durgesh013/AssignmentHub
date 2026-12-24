"""The rules for submissions. Only this file may change a submission's status."""

import logging

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from validation import services as validation
from validation.base import Verdict

from .models import Submission

logger = logging.getLogger(__name__)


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
    """Save a new attempt, then check it. The form has already checked the file."""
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
    check(submission)
    return submission


def decide(opinion):
    """Turn the validator's opinion into (status, review reason).

    Only a confident "valid" skips the teacher.
    """
    Status, Reason = Submission.Status, Submission.ReviewReason
    if opinion.verdict == Verdict.INVALID:
        return Status.NEEDS_REVIEW, Reason.AI_INVALID
    if opinion.verdict == Verdict.UNCERTAIN:
        return Status.NEEDS_REVIEW, Reason.AI_UNCERTAIN
    if opinion.confidence < settings.VALIDATION_MIN_CONFIDENCE:
        return Status.NEEDS_REVIEW, Reason.LOW_CONFIDENCE
    return Status.SUBMITTED, ''


def check(submission):
    """Run the validator and update the status. Work is never lost if it fails."""
    try:
        validator = validation.get_validator()
        opinion = validation.get_opinion(validator, submission)
        with transaction.atomic():  # save the result and status together
            validation.save_result(validator, submission, opinion)
            finish_check(submission, *decide(opinion))
    except Exception:  # whatever goes wrong, a teacher can still review the work
        logger.exception('Automatic check failed for submission %s', submission.pk)
        finish_check(
            submission,
            Submission.Status.NEEDS_REVIEW,
            Submission.ReviewReason.CHECK_FAILED,
        )


def finish_check(submission, status, review_reason):
    # Only change it if it is still waiting, so a decision is never overwritten.
    Submission.objects.filter(
        pk=submission.pk, status=Submission.Status.CHECKING
    ).update(status=status, review_reason=review_reason)
    submission.refresh_from_db(fields=['status', 'review_reason'])
