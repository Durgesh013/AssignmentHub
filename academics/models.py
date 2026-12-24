from django.conf import settings
from django.db import models

from accounts.models import User


class ClassGroup(models.Model):
    """A group of students, such as "BCA Semester 1"."""

    name = models.CharField(max_length=100)
    academic_year = models.CharField(max_length=20, help_text='For example: 2026-27')

    class Meta:
        verbose_name = 'class'
        verbose_name_plural = 'classes'
        ordering = ['name', 'academic_year']
        constraints = [
            models.UniqueConstraint(
                fields=['name', 'academic_year'], name='unique_class_per_year'
            )
        ]

    def __str__(self):
        return f'{self.name} ({self.academic_year})'


class Subject(models.Model):
    name = models.CharField(max_length=100)
    code = models.CharField(max_length=20, unique=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return f'{self.code} - {self.name}'


class TeachingAssignment(models.Model):
    """Says which teacher teaches which subject to which class."""

    # PROTECT stops someone deleting a class, subject or teacher still in use.
    class_group = models.ForeignKey(
        ClassGroup,
        on_delete=models.PROTECT,
        related_name='teaching_assignments',
        verbose_name='class',
    )
    subject = models.ForeignKey(
        Subject, on_delete=models.PROTECT, related_name='teaching_assignments'
    )
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='teaching_assignments',
        limit_choices_to={'role': User.Role.TEACHER},
    )

    class Meta:
        ordering = ['class_group', 'subject']
        constraints = [
            models.UniqueConstraint(
                fields=['class_group', 'subject', 'teacher'],
                name='unique_teaching_assignment',
            )
        ]

    def __str__(self):
        return f'{self.subject} for {self.class_group}, taught by {self.teacher}'


class Enrollment(models.Model):
    """Puts a student in a class. They then see all of that class's subjects."""

    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='enrollments',
        limit_choices_to={'role': User.Role.STUDENT},
    )
    class_group = models.ForeignKey(
        ClassGroup,
        on_delete=models.PROTECT,
        related_name='enrollments',
        verbose_name='class',
    )

    class Meta:
        ordering = ['class_group', 'student']
        constraints = [
            models.UniqueConstraint(
                fields=['student', 'class_group'], name='unique_enrollment'
            )
        ]

    def __str__(self):
        return f'{self.student} in {self.class_group}'
