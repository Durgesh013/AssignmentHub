from django.conf import settings
from django.db import models

from assignments.models import Assignment


class Notification(models.Model):
    """A reminder shown on the student's dashboard, and emailed if possible."""

    class Kind(models.TextChoices):
        DUE_72_HOURS = 'due_72h', 'Due within 3 days'
        DUE_24_HOURS = 'due_24h', 'Due within 24 hours'

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='notifications'
    )
    assignment = models.ForeignKey(
        Assignment, on_delete=models.CASCADE, related_name='notifications'
    )
    kind = models.CharField(max_length=10, choices=Kind)
    due_at = models.DateTimeField()
    message = models.CharField(max_length=300)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    emailed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-pk']  # newest first
        constraints = [
            # Never remind twice. A changed deadline does allow new reminders.
            models.UniqueConstraint(
                fields=['user', 'assignment', 'kind', 'due_at'], name='unique_reminder'
            )
        ]

    def __str__(self):
        return f'{self.user}: {self.message}'
