from uuid import uuid4

from django.conf import settings
from django.db import models
from django.utils import timezone

from assignments.models import Assignment


def pdf_path(submission, filename):
    """Store files under a random name, so names never clash or reveal anything."""
    return f'submissions/{submission.assignment_id}/{uuid4().hex}.pdf'


class Submission(models.Model):
    """One upload. Every resubmission is a new row, so old attempts are kept."""

    class Status(models.TextChoices):
        CHECKING = 'checking', 'Checking'
        NEEDS_REVIEW = 'needs_review', 'Waiting for teacher review'
        SUBMITTED = 'submitted', 'Officially submitted'
        RETURNED = 'returned', 'Returned'

    # PROTECT: an assignment or student with submissions cannot be deleted.
    assignment = models.ForeignKey(
        Assignment, on_delete=models.PROTECT, related_name='submissions'
    )
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='submissions'
    )
    attempt_number = models.PositiveSmallIntegerField()
    pdf = models.FileField(upload_to=pdf_path)
    original_filename = models.CharField(max_length=255)
    uploaded_at = models.DateTimeField(default=timezone.now)
    is_late = models.BooleanField(default=False)
    status = models.CharField(
        max_length=20, choices=Status, default=Status.CHECKING
    )

    class Meta:
        ordering = ['-attempt_number']  # newest attempt first
        constraints = [
            models.UniqueConstraint(
                fields=['assignment', 'student', 'attempt_number'],
                name='unique_attempt_number',
            )
        ]

    def __str__(self):
        return f'{self.student}: {self.assignment}, attempt {self.attempt_number}'
