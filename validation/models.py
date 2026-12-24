from django.db import models

from submissions.models import Submission

from .base import Outcome, Verdict


class ValidationResult(models.Model):
    """What the validator said. Teacher decisions are stored separately."""

    submission = models.OneToOneField(
        Submission, on_delete=models.CASCADE, related_name='validation_result'
    )
    verdict = models.CharField(max_length=10, choices=Verdict)
    confidence = models.FloatField()
    explanation = models.TextField()
    validator_name = models.CharField(max_length=100)
    is_simulated = models.BooleanField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'{self.submission}: {self.get_verdict_display()}'

    @property
    def confidence_percent(self):
        return self.confidence * 100


class CriterionResult(models.Model):
    result = models.ForeignKey(
        ValidationResult, on_delete=models.CASCADE, related_name='criteria'
    )
    # A copy of the text, so later edits to the assignment don't change history.
    criterion = models.CharField(max_length=300)
    outcome = models.CharField(max_length=10, choices=Outcome)
    explanation = models.TextField()

    class Meta:
        ordering = ['pk']

    def __str__(self):
        return f'{self.criterion}: {self.get_outcome_display()}'
