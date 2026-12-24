from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from academics.models import ClassGroup, Enrollment, Subject, TeachingAssignment
from accounts.models import User
from assignments.models import Assignment


class AssignmentTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.teacher = User.objects.create_user('teacher', role=User.Role.TEACHER)
        cls.other_teacher = User.objects.create_user('teacher2', role=User.Role.TEACHER)
        cls.student = User.objects.create_user('student')
        cls.other_student = User.objects.create_user('student2')
        subject = Subject.objects.create(name='Python', code='PY')
        class_a = ClassGroup.objects.create(name='A', academic_year='2026-27')
        class_b = ClassGroup.objects.create(name='B', academic_year='2026-27')
        cls.lesson = TeachingAssignment.objects.create(
            class_group=class_a, subject=subject, teacher=cls.teacher
        )
        cls.other_lesson = TeachingAssignment.objects.create(
            class_group=class_b, subject=subject, teacher=cls.other_teacher
        )
        Enrollment.objects.create(student=cls.student, class_group=class_a)
        Enrollment.objects.create(student=cls.other_student, class_group=class_b)

    def make(self, criteria=('Has a title',), **changes):
        values = {
            'teaching_assignment': self.lesson,
            'title': 'Loops report',
            'instructions': 'Write about loops.',
            'deadline': timezone.now() + timedelta(days=2),
            'max_marks': 20,
        } | changes
        assignment = Assignment.objects.create(**values)
        for text in criteria:
            assignment.criteria.create(description=text)
        return assignment

    def form_data(self, criteria=('Has a title',), **changes):
        deadline = timezone.localtime() + timedelta(days=2)
        data = {
            'teaching_assignment': self.lesson.pk,
            'title': 'Loops report',
            'instructions': 'Write about loops.',
            'deadline': deadline.strftime('%Y-%m-%dT%H:%M'),
            'max_marks': 20,
            'criteria-TOTAL_FORMS': len(criteria),
            'criteria-INITIAL_FORMS': 0,
        }
        for number, text in enumerate(criteria):
            data[f'criteria-{number}-description'] = text
        return data | changes


class TeacherTests(AssignmentTestCase):
    def setUp(self):
        self.client.force_login(self.teacher)

    def create(self, **kwargs):
        return self.client.post(reverse('create_assignment'), self.form_data(**kwargs))

    def test_create_saves_a_draft_with_criteria(self):
        self.create(criteria=['Has a title', '', 'Has a conclusion'], allow_late='on')
        assignment = Assignment.objects.get()
        self.assertFalse(assignment.is_published)
        self.assertTrue(assignment.allow_late)
        self.assertEqual(
            [str(c) for c in assignment.criteria.all()], ['Has a title', 'Has a conclusion']
        )

    def test_deadline_is_read_in_the_local_time_zone(self):
        year = timezone.localtime().year + 1
        self.create(deadline=f'{year}-01-10T17:00')
        deadline = Assignment.objects.get().deadline  # stored in UTC
        self.assertEqual((deadline.hour, deadline.minute), (11, 30))

    def test_bad_values_are_rejected(self):
        for changes in [
            {'max_marks': 0},
            {'max_marks': -5},
            {'deadline': '2020-01-01T10:00'},
            {'title': ''},
            {'teaching_assignment': self.other_lesson.pk},
        ]:
            with self.subTest(changes=changes):
                self.assertEqual(self.create(**changes).status_code, 200)
                self.assertFalse(Assignment.objects.exists())

    def test_publish(self):
        assignment = self.make(question_pdf='questions/test.pdf')
        self.client.post(reverse('publish_assignment', args=[assignment.pk]))
        assignment.refresh_from_db()
        self.assertTrue(assignment.is_published)

    def test_cannot_publish_unfinished_or_expired_work(self):
        pdf = 'questions/test.pdf'
        past = timezone.now() - timedelta(hours=1)
        for assignment, message in [
            (self.make(), 'Attach the question PDF'),
            (self.make(question_pdf=pdf, criteria=()), 'Add at least one'),
            (self.make(question_pdf=pdf, deadline=past), 'already passed'),
        ]:
            url = reverse('publish_assignment', args=[assignment.pk])
            self.assertContains(self.client.post(url, follow=True), message)
            assignment.refresh_from_db()
            self.assertFalse(assignment.is_published)

    def test_opening_the_publish_link_does_not_publish(self):
        url = reverse('publish_assignment', args=[self.make().pk])
        self.assertEqual(self.client.get(url).status_code, 405)

    def edit_data(self, assignment, **changes):
        criterion = assignment.criteria.get()
        deadline = timezone.localtime(assignment.deadline)
        return self.form_data(
            **{
                'deadline': deadline.strftime('%Y-%m-%dT%H:%M'),
                'criteria-INITIAL_FORMS': 1,
                'criteria-0-id': criterion.pk,
            }
            | changes
        )

    def test_edit_after_the_deadline_can_fix_text(self):
        past = (timezone.now() - timedelta(days=1)).replace(second=0, microsecond=0)
        assignment = self.make(is_published=True, deadline=past)
        url = reverse('edit_assignment', args=[assignment.pk])
        self.assertContains(self.client.get(url), 'Loops report')
        self.client.post(url, self.edit_data(assignment, title='Fixed title'))
        assignment.refresh_from_db()
        self.assertEqual(assignment.title, 'Fixed title')

    def test_published_assignment_keeps_its_class_and_a_criterion(self):
        assignment = self.make(is_published=True)
        second = TeachingAssignment.objects.create(
            class_group=self.other_lesson.class_group,
            subject=self.lesson.subject,
            teacher=self.teacher,
        )
        url = reverse('edit_assignment', args=[assignment.pk])
        self.client.post(url, self.edit_data(assignment, teaching_assignment=second.pk))
        response = self.client.post(
            url, self.edit_data(assignment, **{'criteria-0-DELETE': 'on'})
        )
        self.assertContains(response, 'needs at least one criterion')
        assignment.refresh_from_db()
        self.assertEqual(assignment.teaching_assignment, self.lesson)
        self.assertEqual(assignment.criteria.count(), 1)

    def test_teacher_cannot_touch_another_teachers_assignment(self):
        assignment = self.make(teaching_assignment=self.other_lesson, title='Secret')
        for name in ['teacher_assignment', 'edit_assignment']:
            url = reverse(name, args=[assignment.pk])
            self.assertEqual(self.client.get(url).status_code, 404)
        url = reverse('publish_assignment', args=[assignment.pk])
        self.assertEqual(self.client.post(url).status_code, 404)
        self.assertNotContains(self.client.get(reverse('teacher_dashboard')), 'Secret')


class StudentTests(AssignmentTestCase):
    def status(self, user, assignment):
        self.client.force_login(user)
        url = reverse('student_assignment', args=[assignment.pk])
        return self.client.get(url).status_code

    def test_student_sees_published_work_for_their_class(self):
        assignment = self.make(is_published=True)
        self.assertEqual(self.status(self.student, assignment), 200)
        self.assertContains(self.client.get(reverse('student_dashboard')), 'Loops report')

    def test_drafts_and_other_classes_are_hidden(self):
        draft = self.make(title='Hidden draft')
        published = self.make(title='For class A', is_published=True)
        self.assertEqual(self.status(self.student, draft), 404)
        self.assertNotContains(
            self.client.get(reverse('student_dashboard')), 'Hidden draft'
        )
        self.assertEqual(self.status(self.other_student, published), 404)
        self.assertNotContains(
            self.client.get(reverse('student_dashboard')), 'For class A'
        )

    def test_students_cannot_use_teacher_pages(self):
        assignment = self.make(is_published=True)
        self.client.force_login(self.student)
        for url in [
            reverse('create_assignment'),
            reverse('teacher_assignment', args=[assignment.pk]),
            reverse('edit_assignment', args=[assignment.pk]),
        ]:
            self.assertEqual(self.client.get(url).status_code, 403)

    def test_deadline_labels(self):
        past = timezone.now() - timedelta(hours=1)
        self.client.force_login(self.student)
        for changes, label in [
            ({}, 'Open'),
            ({'deadline': past}, 'Closed'),
            ({'deadline': past, 'allow_late': True}, 'Late submissions allowed'),
        ]:
            with self.subTest(label=label):
                assignment = self.make(is_published=True, **changes)
                url = reverse('student_assignment', args=[assignment.pk])
                self.assertContains(self.client.get(url), f'>{label}</span>')
