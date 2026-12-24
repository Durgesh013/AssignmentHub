from uuid import uuid4

from django.conf import settings
from django.db import models
from django.utils import timezone

from assignments.models import Assignment


def pdf_path(submission, filename):
    """Store files under a random name, so names never clash or reveal anything."""
    return f'submissions/{submission.assignment_id}/{uuid4().hex}.pdf'


class SubmissionQuerySet(models.QuerySet):
    def for_teacher(self, user):
        return self.filter(assignment__teaching_assignment__teacher=user)

    def waiting_for(self, user):
        """The teacher's review queue, with the oldest work first."""
        return (
            self.for_teacher(user)
            .filter(status=Submission.Status.NEEDS_REVIEW)
            .order_by('uploaded_at')
        )

    def with_history(self):
        """Load the AI result, decisions and dispute together, for speed."""
        return self.select_related('validation_result', 'dispute').prefetch_related(
            'validation_result__criteria', 'decisions__teacher'
        )


class Submission(models.Model):
    """One upload. Every resubmission is a new row, so old attempts are kept."""

    class Status(models.TextChoices):
        CHECKING = 'checking', 'Checking'
        NEEDS_REVIEW = 'needs_review', 'Waiting for teacher review'
        SUBMITTED = 'submitted', 'Officially submitted'
        RETURNED = 'returned', 'Returned'

    class ReviewReason(models.TextChoices):
        AI_INVALID = 'ai_invalid', 'The AI says it is not valid'
        AI_UNCERTAIN = 'ai_uncertain', 'The AI is uncertain'
        LOW_CONFIDENCE = 'low_confidence', 'The AI has low confidence'
        CHECK_FAILED = 'check_failed', 'The automatic check failed'
        DISPUTED = 'disputed', 'The student disputes the decision'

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
    # Why a teacher needs to look at it. Empty if no review was needed.
    review_reason = models.CharField(
        max_length=20, choices=ReviewReason, blank=True
    )

    objects = SubmissionQuerySet.as_manager()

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

    @property
    def resubmit_by(self):
        """The extra time the teacher gave when returning this, if any."""
        if self.status != self.Status.RETURNED:
            return None
        decision = self.decisions.last()
        return decision.resubmit_by if decision else None


class ReviewDecision(models.Model):
    """A teacher's decision. The AI's result is kept, never overwritten."""

    class Action(models.TextChoices):
        ACCEPT = 'accept', 'Accepted'
        RETURN = 'return', 'Returned'

    submission = models.ForeignKey(
        Submission, on_delete=models.CASCADE, related_name='decisions'
    )
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='decisions'
    )
    action = models.CharField(max_length=10, choices=Action)
    reason = models.TextField(blank=True)
    resubmit_by = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['pk']  # oldest first

    def __str__(self):
        return f'{self.submission}: {self.get_action_display()}'


class Dispute(models.Model):
    """A student asking for a second look. OneToOne means one per attempt."""

    submission = models.OneToOneField(
        Submission, on_delete=models.CASCADE, related_name='dispute'
    )
    message = models.TextField(max_length=1000)
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f'Dispute about {self.submission}'
