from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from submissions.models import Submission


class GradeQuerySet(models.QuerySet):
    def visible_to(self, student):
        """Students see only published marks for official work."""
        return self.filter(
            submission__student=student,
            submission__status=Submission.Status.SUBMITTED,
            is_published=True,
        )


class Grade(models.Model):
    """Marks given by a teacher. Deliberately not linked to the AI's result."""

    submission = models.OneToOneField(
        Submission, on_delete=models.PROTECT, related_name='grade'
    )
    # Two decimal places, so half marks such as 7.5 work.
    marks = models.DecimalField(
        max_digits=7, decimal_places=2, validators=[MinValueValidator(0)]
    )
    feedback = models.TextField(blank=True)
    graded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='grades_given'
    )
    is_published = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    objects = GradeQuerySet.as_manager()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(marks__gte=0), name='marks_not_negative'
            )
        ]

    def __str__(self):
        return f'{self.submission}: {self.marks}'
