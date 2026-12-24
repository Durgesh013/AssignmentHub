from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models


class AssignmentHubUserManager(UserManager):
    def create_superuser(self, username, email=None, password=None, **extra_fields):
        # Accounts made with "createsuperuser" are administrators.
        extra_fields.setdefault('role', User.Role.ADMIN)
        return super().create_superuser(username, email, password, **extra_fields)


class User(AbstractUser):
    """Django's normal user, plus a role."""

    class Role(models.TextChoices):
        STUDENT = 'student', 'Student'
        TEACHER = 'teacher', 'Teacher'
        ADMIN = 'admin', 'Administrator'

    role = models.CharField(max_length=10, choices=Role, default=Role.STUDENT)

    objects = AssignmentHubUserManager()

    def save(self, *args, **kwargs):
        # The role alone decides who can use the admin site.
        self.is_staff = self.is_superuser = self.role == self.Role.ADMIN
        super().save(*args, **kwargs)
