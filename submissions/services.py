"""The rules for submissions. Only this file may change a submission's status."""

import logging

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from validation import services as validation
from validation.base import Verdict

from .models import Dispute, ReviewDecision, Submission

logger = logging.getLogger(__name__)


class ActionNotAllowed(Exception):
    """This cannot be done right now. The message says why."""


def upload_deadline(assignment, latest):
    """The deadline, or the teacher's later "resubmit by" time if there is one."""
    resubmit_by = latest.resubmit_by if latest else None
    return max(assignment.deadline, resubmit_by) if resubmit_by else assignment.deadline


def upload_block_reason(assignment, latest):
    """Return why a student cannot upload, or None if they can.

    "latest" is the student's newest attempt, or None if there is none.
    """
    if latest and latest.status != Submission.Status.RETURNED:
        return 'You have already uploaded your work for this assignment.'
    is_past = timezone.now() > upload_deadline(assignment, latest)
    if is_past and not assignment.allow_late:
        return 'The deadline has passed and late submissions are not allowed.'
    return None


def submit(assignment, student, pdf):
    """Save a new attempt, then check it. The form has already checked the file."""
    latest = assignment.submissions.filter(student=student).first()
    reason = upload_block_reason(assignment, latest)
    if reason:
        raise ActionNotAllowed(reason)

    now = timezone.now()
    submission = Submission(
        assignment=assignment,
        student=student,
        attempt_number=latest.attempt_number + 1 if latest else 1,
        pdf=pdf,
        original_filename=pdf.name,
        uploaded_at=now,
        # If the first attempt was late, a resubmission still counts as late.
        is_late=bool(latest and latest.is_late)
        or now > upload_deadline(assignment, latest),
    )
    try:
        with transaction.atomic():
            submission.save()
    except IntegrityError:
        # A double click can send the same upload twice. The database keeps the
        # first one, and we delete the second one's leftover file.
        submission.pdf.delete(save=False)
        raise ActionNotAllowed(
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
    change_status(submission, [Submission.Status.CHECKING], status, review_reason)


def change_status(submission, allowed_from, status, review_reason=''):
    """Change the status only if it is still one we expect. Says if it worked.

    The check and the change happen in one database step, so two people
    clicking at the same moment cannot both succeed.
    """
    changed = Submission.objects.filter(
        pk=submission.pk, status__in=allowed_from
    ).update(status=status, review_reason=review_reason)
    submission.refresh_from_db(fields=['status', 'review_reason'])
    return bool(changed)


def accept(submission, teacher, reason=''):
    """Make a waiting submission official. Its upload time stays the same."""
    _save_decision(
        submission,
        teacher,
        allowed_from=[Submission.Status.NEEDS_REVIEW],
        status=Submission.Status.SUBMITTED,
        action=ReviewDecision.Action.ACCEPT,
        reason=reason,
    )


def return_work(submission, teacher, reason, resubmit_by=None):
    """Send work back. Also overrides an AI "valid" that was wrong."""
    if Submission.objects.filter(pk=submission.pk, grade__is_published=True).exists():
        raise ActionNotAllowed(
            'The student can already see marks for this work. Hide them first.'
        )
    _save_decision(
        submission,
        teacher,
        allowed_from=[Submission.Status.NEEDS_REVIEW, Submission.Status.SUBMITTED],
        status=Submission.Status.RETURNED,
        action=ReviewDecision.Action.RETURN,
        reason=reason,
        resubmit_by=resubmit_by,
    )


@transaction.atomic
def _save_decision(submission, teacher, *, allowed_from, status, **details):
    if not change_status(submission, allowed_from, status):
        raise ActionNotAllowed('This submission has already been dealt with.')
    ReviewDecision.objects.create(submission=submission, teacher=teacher, **details)
    Dispute.objects.filter(submission=submission, resolved_at=None).update(
        resolved_at=timezone.now()
    )


def can_dispute(submission):
    """Only the newest attempt, only if returned, and only once."""
    newest = Submission.objects.filter(
        assignment=submission.assignment_id, student=submission.student_id
    ).first()
    return (
        submission.status == Submission.Status.RETURNED
        and submission == newest
        and not Dispute.objects.filter(submission=submission).exists()
    )


@transaction.atomic
def dispute(submission, message):
    if not can_dispute(submission) or not change_status(
        submission,
        [Submission.Status.RETURNED],
        Submission.Status.NEEDS_REVIEW,
        Submission.ReviewReason.DISPUTED,
    ):
        raise ActionNotAllowed('You cannot dispute this attempt.')
    Dispute.objects.create(submission=submission, message=message)


def tracking_rows(assignment):
    """One row per student in the class, including those with no upload."""
    latest = {
        submission.student_id: submission
        for submission in assignment.submissions.select_related(
            'student', 'validation_result'
        ).order_by('attempt_number')
    }
    enrollments = assignment.teaching_assignment.class_group.enrollments
    students = {e.student_id: e.student for e in enrollments.select_related('student')}
    # Keep students who left the class after uploading something.
    for submission in latest.values():
        students.setdefault(submission.student_id, submission.student)
    return [
        {'student': student, 'submission': latest.get(student.pk)}
        for student in sorted(students.values(), key=lambda s: s.username)
    ]
