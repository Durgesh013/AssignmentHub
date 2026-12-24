from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from academics.models import ClassGroup, Enrollment, Subject, TeachingAssignment
from accounts.models import User
from assignments.models import Assignment

DEMO_PASSWORD = 'demo-pass-123'


class Command(BaseCommand):
    help = 'Add sample people, classes and subjects. Safe to run more than once.'

    @transaction.atomic
    def handle(self, *args, **options):
        # The demo password is public, so never create these on a real site.
        if not settings.DEBUG:
            raise CommandError('seed_demo only runs when DEBUG=True.')

        self.make_user('demo_admin', 'Asha', User.Role.ADMIN)
        maths_teacher = self.make_user('demo_teacher1', 'Meera', User.Role.TEACHER)
        python_teacher = self.make_user('demo_teacher2', 'Rohan', User.Role.TEACHER)
        students = [
            self.make_user(f'demo_student{number}', name, User.Role.STUDENT)
            for number, name in enumerate(['Anu', 'Bilal', 'Chitra', 'Dev'], start=1)
        ]

        class_a, _ = ClassGroup.objects.get_or_create(
            name='Demo Class A', academic_year='2026-27'
        )
        class_b, _ = ClassGroup.objects.get_or_create(
            name='Demo Class B', academic_year='2026-27'
        )
        maths, _ = Subject.objects.get_or_create(
            code='DEMO-MATH', defaults={'name': 'Mathematics'}
        )
        python, _ = Subject.objects.get_or_create(
            code='DEMO-PY', defaults={'name': 'Python Programming'}
        )

        for class_group, subject, teacher in [
            (class_a, maths, maths_teacher),
            (class_a, python, python_teacher),
            (class_b, python, python_teacher),
        ]:
            TeachingAssignment.objects.get_or_create(
                class_group=class_group, subject=subject, teacher=teacher
            )

        # Students 1 and 2 are in class A; students 3 and 4 are in class B.
        for student, class_group in zip(students, [class_a, class_a, class_b, class_b]):
            Enrollment.objects.get_or_create(student=student, class_group=class_group)

        lesson = TeachingAssignment.objects.get(class_group=class_a, subject=python)
        assignment, created = Assignment.objects.get_or_create(
            teaching_assignment=lesson,
            title='Demo: Python loops report',
            defaults={
                'instructions': 'Write a short report explaining for and while loops.',
                'deadline': timezone.now() + timedelta(days=7),
                'max_marks': 20,
                'is_published': True,
            },
        )
        if created:
            for text in ['Explains both types of loop', 'Includes a code example']:
                assignment.criteria.create(description=text)

        self.stdout.write(
            self.style.SUCCESS('Demo data is ready. Log in with any of these:')
        )
        self.stdout.write('  demo_admin, demo_teacher1-2, demo_student1-4')
        self.stdout.write(f'  Password for new demo accounts: {DEMO_PASSWORD}')

    def make_user(self, username, first_name, role):
        user, created = User.objects.get_or_create(
            username=username, defaults={'first_name': first_name, 'role': role}
        )
        if not user.email:
            # example.com is reserved for examples, so nobody receives these.
            user.email = f'{username}@example.com'
            user.save()
        if created:
            user.set_password(DEMO_PASSWORD)
            user.save()
        return user
