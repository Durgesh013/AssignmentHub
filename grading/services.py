from django.db import transaction

from submissions.models import Submission
from submissions.services import ActionNotAllowed, tracking_rows

from .models import Grade


@transaction.atomic
def save_grade(submission, teacher, *, marks, feedback, publish):
    """Save marks for official work. "publish" decides if the student sees them."""
    is_official = Submission.objects.filter(
        pk=submission.pk, status=Submission.Status.SUBMITTED
    ).exists()
    if not is_official:
        raise ActionNotAllowed('Only officially submitted work can be marked.')
    Grade.objects.update_or_create(
        submission=submission,
        defaults={
            'marks': marks,
            'feedback': feedback,
            'graded_by': teacher,
            'is_published': publish,
        },
    )


def publish_all(assignment):
    """Publish every hidden mark for official work. Returns how many."""
    return Grade.objects.filter(
        submission__assignment=assignment,
        submission__status=Submission.Status.SUBMITTED,
        is_published=False,
    ).update(is_published=True)


def class_rows(assignment):
    """The student progress rows, with each student's marks added."""
    rows = tracking_rows(assignment)
    grades = Grade.objects.filter(
        submission__assignment=assignment,
        submission__status=Submission.Status.SUBMITTED,
    )
    by_submission = {grade.submission_id: grade for grade in grades}
    for row in rows:
        submission = row['submission']
        row['grade'] = by_submission.get(submission.pk) if submission else None
    return rows
