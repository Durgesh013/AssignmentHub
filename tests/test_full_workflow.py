"""One test that follows a piece of work from beginning to end."""

import csv
from datetime import timedelta
from io import StringIO

from django.urls import reverse
from django.utils import timezone

from assignments.models import Assignment
from submissions.models import Submission
from submissions.tests.test_upload import SubmissionTestCase, make_pdf


class FullWorkflowTest(SubmissionTestCase):
    """Uses only the web pages, just as real people would."""

    def post(self, user, name, pk=None, **data):
        self.client.force_login(user)
        url = reverse(name, args=[pk] if pk else [])
        response = self.client.post(url, data, follow=True)
        self.assertEqual(response.status_code, 200)
        return response

    def test_from_new_assignment_to_exported_marks(self):
        # The teacher writes an assignment and publishes it.
        deadline = timezone.localtime() + timedelta(days=3)
        self.post(
            self.teacher,
            'create_assignment',
            **{
                'teaching_assignment': self.assignment.teaching_assignment_id,
                'title': 'Final project',
                'question_pdf': make_pdf('questions.pdf'),
                'deadline': deadline.strftime('%Y-%m-%dT%H:%M'),
                'max_marks': 50,
                'criteria-TOTAL_FORMS': 1,
                'criteria-INITIAL_FORMS': 0,
                'criteria-0-description': 'Answers every question',
            },
        )
        pk = Assignment.objects.get(title='Final project').pk
        self.post(self.teacher, 'publish_assignment', pk)

        # The student uploads. The AI says it is not valid.
        page = self.post(
            self.student, 'student_assignment', pk, pdf=make_pdf('sim_invalid.pdf')
        )
        self.assertContains(page, 'Waiting for teacher review')
        first = Submission.objects.get(assignment=pk)

        # The teacher agrees and returns it.
        self.client.force_login(self.teacher)
        self.assertContains(self.client.get(reverse('review_queue')), 'Final project')
        self.post(
            self.teacher, 'review_submission', first.pk,
            action='return', reason='Question 3 is missing',
        )

        # The student reads why and uploads again. This time the AI is unsure.
        self.client.force_login(self.student)
        page = self.client.get(reverse('student_assignment', args=[pk]))
        self.assertContains(page, 'Question 3 is missing')
        self.post(self.student, 'student_assignment', pk, pdf=make_pdf('sim_uncertain.pdf'))
        second = Submission.objects.get(assignment=pk, attempt_number=2)

        # The teacher accepts it, then gives and publishes marks.
        self.post(self.teacher, 'review_submission', second.pk, action='accept')
        self.post(
            self.teacher, 'grade_submission', second.pk,
            marks='42.5', feedback='Much better', publish='1',
        )

        # The student sees the marks.
        self.client.force_login(self.student)
        page = self.client.get(reverse('student_marks'))
        self.assertContains(page, '42.50 / 50')
        self.assertContains(page, 'Much better')

        # The teacher exports them.
        self.client.force_login(self.teacher)
        response = self.client.get(reverse('export_marks', args=[pk]))
        rows = list(csv.DictReader(StringIO(response.content.decode('utf-8-sig'))))
        marks = {row['Username']: row['Marks'] for row in rows}
        self.assertEqual(marks, {'student': '42.50', 'classmate': ''})

        # Both attempts and both AI results are still on record.
        first.refresh_from_db()
        self.assertEqual(first.status, Submission.Status.RETURNED)
        self.assertEqual(first.validation_result.verdict, 'invalid')
        self.assertEqual(second.validation_result.verdict, 'uncertain')
