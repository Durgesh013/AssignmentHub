from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

from academics.models import TeachingAssignment


class AssignmentQuerySet(models.QuerySet):
    """The two access rules: who may manage an assignment, and who may see it."""

    def for_teacher(self, user):
        return self.filter(teaching_assignment__teacher=user)

    def for_student(self, user):
        return self.filter(
            is_published=True,
            teaching_assignment__class_group__enrollments__student=user,
        )


class Assignment(models.Model):
    teaching_assignment = models.ForeignKey(
        TeachingAssignment,
        on_delete=models.PROTECT,
        related_name='assignments',
        verbose_name='class and subject',
    )
    title = models.CharField(max_length=200)
    instructions = models.TextField()
    deadline = models.DateTimeField()
    max_marks = models.PositiveSmallIntegerField(
        'maximum marks', validators=[MinValueValidator(1)]
    )
    allow_late = models.BooleanField('allow late submissions', default=False)
    is_published = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = AssignmentQuerySet.as_manager()

    class Meta:
        ordering = ['deadline', 'title']
        constraints = [
            models.CheckConstraint(
                condition=models.Q(max_marks__gte=1), name='max_marks_at_least_1'
            )
        ]

    def __str__(self):
        return self.title

    @property
    def is_past_deadline(self):
        return timezone.now() > self.deadline

    def publish_problems(self):
        """Return the reasons this cannot be published yet (empty if it can)."""
        problems = []
        if self.is_past_deadline:
            problems.append('The deadline has already passed. Choose a later one.')
        if not self.criteria.exists():
            problems.append('Add at least one validation criterion.')
        return problems


class ValidationCriterion(models.Model):
    """One thing the AI checks, such as "Includes a conclusion". Not for marks."""

    assignment = models.ForeignKey(
        Assignment, on_delete=models.CASCADE, related_name='criteria'
    )
    description = models.CharField(max_length=300)

    class Meta:
        verbose_name_plural = 'validation criteria'
        ordering = ['pk']  # the order the teacher added them

    def __str__(self):
        return self.description
