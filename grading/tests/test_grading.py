import csv
from decimal import Decimal
from io import StringIO

from django.urls import reverse
from django.utils import timezone

from grading.models import Grade
from grading.views import safe_cell
from submissions import services
from submissions.models import Submission
from submissions.tests.test_upload import SubmissionTestCase, make_pdf

Status = Submission.Status


class GradingTestCase(SubmissionTestCase):
    def setUp(self):
        super().setUp()
        self.submission = services.submit(self.assignment, self.student, make_pdf())
        self.assignment_page = reverse('teacher_assignment', args=[self.assignment.pk])
        self.client.force_login(self.teacher)

    def mark(self, marks='15', publish=False, user=None, **data):
        self.client.force_login(user or self.teacher)
        data |= {'marks': marks} | ({'publish': '1'} if publish else {})
        url = reverse('grade_submission', args=[self.submission.pk])
        return self.client.post(url, data, follow=True)


class MarkingTests(GradingTestCase):
    def test_checking_never_creates_marks(self):
        self.assertEqual(self.submission.status, Status.SUBMITTED)
        self.assertFalse(Grade.objects.exists())

    def test_marks_must_be_from_zero_to_the_maximum(self):
        for bad in ['-1', '20.5', '21', '', 'abc', 'NaN']:
            with self.subTest(marks=bad):
                self.mark(bad)
                self.assertFalse(Grade.objects.exists())
        for good in ['0', '7.5', '20']:
            with self.subTest(marks=good):
                self.mark(good)
                self.assertEqual(Grade.objects.get().marks, Decimal(good))

    def test_only_official_work_can_be_marked(self):
        for status in [Status.CHECKING, Status.NEEDS_REVIEW, Status.RETURNED]:
            with self.subTest(status=status):
                Submission.objects.update(status=status)
                self.assertContains(self.mark(), 'Only officially submitted')
                self.assertFalse(Grade.objects.exists())

    def test_other_people_cannot_give_marks(self):
        self.assertEqual(self.mark(user=self.other_teacher).status_code, 404)
        self.assertEqual(self.mark(user=self.student).status_code, 403)
        self.assertFalse(Grade.objects.exists())

    def test_published_marks_must_be_hidden_before_returning(self):
        self.mark(publish=True)
        with self.assertRaises(services.ActionNotAllowed):
            services.return_work(self.submission, self.teacher, 'Wrong topic')
        self.mark(publish=False)
        services.return_work(self.submission, self.teacher, 'Wrong topic')
        self.assertEqual(self.submission.status, Status.RETURNED)

    def test_maximum_cannot_drop_below_given_marks(self):
        self.mark('15')
        criterion = self.assignment.criteria.create(description='Has a title')
        deadline = timezone.localtime(self.assignment.deadline)
        data = {
            'title': 'Loops report',
            'deadline': deadline.strftime('%Y-%m-%dT%H:%M'),
            'criteria-TOTAL_FORMS': 1,
            'criteria-INITIAL_FORMS': 1,
            'criteria-0-id': criterion.pk,
            'criteria-0-description': 'Has a title',
        }
        url = reverse('edit_assignment', args=[self.assignment.pk])
        response = self.client.post(url, data | {'max_marks': 10})
        self.assertContains(response, 'already has more marks')
        self.assertEqual(self.client.post(url, data | {'max_marks': 15}).status_code, 302)


class StudentViewTests(GradingTestCase):
    def pages(self, user=None):
        self.client.force_login(user or self.student)
        return [self.client.get(self.url), self.client.get(reverse('student_marks'))]

    def test_hidden_marks_are_not_shown(self):
        self.mark('13', feedback='Secret feedback')
        for page in self.pages():
            self.assertNotContains(page, '13 / 20')
            self.assertNotContains(page, 'Secret feedback')

    def test_published_marks_and_feedback_are_shown_only_to_that_student(self):
        self.mark('7.5', publish=True, feedback='Good examples')
        for page in self.pages():
            self.assertContains(page, '7.50 / 20')
            self.assertContains(page, 'Good examples')
        for page in self.pages(self.classmate):
            self.assertNotContains(page, 'Good examples')

    def test_publish_all(self):
        self.mark('13')
        url = reverse('publish_marks', args=[self.assignment.pk])
        self.client.force_login(self.other_teacher)
        self.assertEqual(self.client.post(url).status_code, 404)
        self.assertFalse(Grade.objects.get().is_published)
        self.client.force_login(self.teacher)
        self.client.post(url)
        self.assertTrue(Grade.objects.get().is_published)


class ExportTests(GradingTestCase):
    def export(self):
        response = self.client.get(reverse('export_marks', args=[self.assignment.pk]))
        self.assertIn('loops-report-marks.csv', response['Content-Disposition'])
        rows = csv.DictReader(StringIO(response.content.decode('utf-8-sig')))
        return {row['Username']: row for row in rows}

    def test_export_has_the_whole_class(self):
        self.mark('7.5', feedback='=1+1')
        rows = self.export()
        self.assertEqual(rows['student']['Marks'], '7.50')
        self.assertEqual(rows['student']['Maximum marks'], '20')
        self.assertEqual(rows['student']['Published'], 'No')
        self.assertEqual(rows['student']['Feedback'], "'=1+1")
        self.assertEqual(rows['classmate']['Status'], 'Not uploaded')
        self.assertEqual(rows['classmate']['Marks'], '')

    def test_marks_for_returned_work_are_left_out(self):
        self.mark('13')
        services.return_work(self.submission, self.teacher, 'Wrong topic')
        self.assertEqual(self.export()['student']['Marks'], '')
        self.assertNotContains(self.client.get(self.assignment_page), '13 / 20')

    def test_only_the_teacher_can_export(self):
        url = reverse('export_marks', args=[self.assignment.pk])
        for user, status in [(self.other_teacher, 404), (self.student, 403)]:
            self.client.force_login(user)
            self.assertEqual(self.client.get(url).status_code, status)

    def test_formulas_are_made_safe(self):
        for text in ['=1+1', '+1', '-1', '@SUM(A1)', ' =1', '\t=1']:
            self.assertEqual(safe_cell(text), "'" + text)
        self.assertEqual(safe_cell('Well done'), 'Well done')
