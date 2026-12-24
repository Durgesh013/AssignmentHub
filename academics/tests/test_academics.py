from io import StringIO

from django.core.exceptions import ValidationError
from django.core.management import CommandError, call_command
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse

from academics.models import ClassGroup, Enrollment, Subject, TeachingAssignment
from accounts.models import User
from assignments.models import Assignment


class AcademicsTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user('admin', role=User.Role.ADMIN)
        cls.teacher = User.objects.create_user('teacher', role=User.Role.TEACHER)
        cls.student = User.objects.create_user('student')
        cls.class_a = ClassGroup.objects.create(name='A', academic_year='2026-27')
        cls.class_b = ClassGroup.objects.create(name='B', academic_year='2026-27')
        cls.maths = Subject.objects.create(name='Maths', code='M1')
        cls.art = Subject.objects.create(name='Art', code='A1')


class ModelRuleTests(AcademicsTestCase):
    def test_student_cannot_be_enrolled_twice_in_one_class(self):
        Enrollment.objects.create(student=self.student, class_group=self.class_a)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Enrollment.objects.create(student=self.student, class_group=self.class_a)

    def test_only_teachers_can_teach(self):
        item = TeachingAssignment(
            class_group=self.class_a, subject=self.maths, teacher=self.student
        )
        with self.assertRaises(ValidationError):
            item.full_clean()
        item.teacher = self.teacher
        item.full_clean()

    def test_only_students_can_be_enrolled(self):
        with self.assertRaises(ValidationError):
            Enrollment(student=self.teacher, class_group=self.class_a).full_clean()


class AdminSiteTests(AcademicsTestCase):
    def test_only_administrators_can_open_the_admin_site(self):
        for user, status in [(self.admin, 200), (self.teacher, 302), (self.student, 302)]:
            with self.subTest(user=user.username):
                self.client.force_login(user)
                response = self.client.get(reverse('admin:index'))
                self.assertEqual(response.status_code, status)

    def test_changing_the_role_removes_admin_access(self):
        self.admin.role = User.Role.TEACHER
        self.admin.save()
        self.assertFalse(self.admin.is_staff or self.admin.is_superuser)

    def test_admin_pages_open(self):
        self.client.force_login(self.admin)
        pages = ['classgroup', 'subject', 'teachingassignment', 'enrollment']
        urls = [f'admin:academics_{p}_{a}' for p in pages for a in ('changelist', 'add')]
        urls += ['admin:accounts_user_changelist', 'admin:accounts_user_add']
        for name in urls:
            with self.subTest(page=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)
        url = reverse('admin:accounts_user_change', args=[self.student.pk])
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_class_page_can_add_a_teacher_and_student(self):
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse('admin:academics_classgroup_change', args=[self.class_a.pk]),
            {
                'name': 'A',
                'academic_year': '2026-27',
                'teaching_assignments-TOTAL_FORMS': 1,
                'teaching_assignments-INITIAL_FORMS': 0,
                'teaching_assignments-0-subject': self.maths.pk,
                'teaching_assignments-0-teacher': self.teacher.pk,
                'enrollments-TOTAL_FORMS': 1,
                'enrollments-INITIAL_FORMS': 0,
                'enrollments-0-student': self.student.pk,
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.class_a.teaching_assignments.get().teacher, self.teacher)
        self.assertEqual(self.class_a.enrollments.get().student, self.student)


class DashboardTests(AcademicsTestCase):
    def setUp(self):
        TeachingAssignment.objects.create(
            class_group=self.class_a, subject=self.maths, teacher=self.teacher
        )
        other = User.objects.create_user('other', role=User.Role.TEACHER)
        TeachingAssignment.objects.create(
            class_group=self.class_b, subject=self.art, teacher=other
        )
        Enrollment.objects.create(student=self.student, class_group=self.class_a)

    def test_people_see_only_their_own_subjects(self):
        for user, page in [
            (self.student, 'student_dashboard'),
            (self.teacher, 'teacher_dashboard'),
        ]:
            with self.subTest(user=user.username):
                self.client.force_login(user)
                response = self.client.get(reverse(page))
                self.assertContains(response, 'Maths')
                self.assertNotContains(response, 'Art')


class SeedDemoTests(TestCase):
    @override_settings(DEBUG=True)
    def test_running_twice_adds_nothing_extra(self):
        call_command('seed_demo', stdout=StringIO())
        call_command('seed_demo', stdout=StringIO())
        self.assertEqual(User.objects.count(), 7)
        self.assertEqual(TeachingAssignment.objects.count(), 3)
        self.assertEqual(Enrollment.objects.count(), 4)
        self.assertEqual(Assignment.objects.get().criteria.count(), 2)
        self.assertTrue(self.client.login(username='demo_student1', password='demo-pass-123'))

    @override_settings(DEBUG=False)
    def test_refuses_to_run_on_a_real_site(self):
        with self.assertRaises(CommandError):
            call_command('seed_demo', stdout=StringIO())
        self.assertFalse(User.objects.exists())
