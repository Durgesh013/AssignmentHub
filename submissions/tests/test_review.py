import logging
from datetime import timedelta

from django.urls import reverse
from django.utils import timezone

from submissions import services
from submissions.models import Dispute, ReviewDecision, Submission

from .test_upload import SubmissionTestCase, make_pdf

Status = Submission.Status


class ReviewTestCase(SubmissionTestCase):
    def setUp(self):
        super().setUp()
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, logging.NOTSET)

    def add(self, name='sim_invalid.pdf', student=None):
        return services.submit(self.assignment, student or self.student, make_pdf(name))

    def review(self, submission, action, user=None, **data):
        self.client.force_login(user or self.teacher)
        response = self.client.post(
            reverse('review_submission', args=[submission.pk]),
            {'action': action} | data,
            follow=True,
        )
        submission.refresh_from_db()
        return response

    def send_dispute(self, submission, user=None, message='Please look again'):
        self.client.force_login(user or self.student)
        response = self.client.post(
            reverse('dispute_submission', args=[submission.pk]),
            {'message': message},
            follow=True,
        )
        submission.refresh_from_db()
        return response


class TeacherPageTests(ReviewTestCase):
    def test_queue_has_only_work_that_needs_a_person(self):
        self.add('report.pdf')
        waiting = self.add('sim_error.pdf', self.classmate)
        self.client.force_login(self.teacher)
        response = self.client.get(reverse('review_queue'))
        self.assertEqual(list(response.context['waiting']), [waiting])
        self.assertContains(response, 'The automatic check failed')
        self.assertContains(
            self.client.get(reverse('teacher_dashboard')), 'Review queue (1)'
        )

    def test_other_people_cannot_review(self):
        submission = self.add()
        self.review(submission, 'accept', user=self.other_teacher)
        self.review(submission, 'accept', user=self.student)
        self.assertEqual(submission.status, Status.NEEDS_REVIEW)
        self.client.force_login(self.other_teacher)
        response = self.client.get(reverse('review_queue'))
        self.assertEqual(list(response.context['waiting']), [])

    def test_tracking_includes_students_who_uploaded_nothing(self):
        self.add()
        self.client.force_login(self.teacher)
        url = reverse('teacher_assignment', args=[self.assignment.pk])
        response = self.client.get(url)
        rows = {r['student'].username: r['submission'] for r in response.context['rows']}
        self.assertEqual(rows['student'].attempt_number, 1)
        self.assertIsNone(rows['classmate'])
        self.assertContains(response, 'Not uploaded')

    def test_pdf_can_be_shown_inside_the_review_page(self):
        submission = self.add()
        self.client.force_login(self.teacher)
        page = self.client.get(reverse('review_submission', args=[submission.pk]))
        self.assertContains(page, '<iframe')
        response = self.client.get(reverse('submission_file', args=[submission.pk]))
        self.assertEqual(response['X-Frame-Options'], 'SAMEORIGIN')
        response.close()


class DecisionTests(ReviewTestCase):
    def test_accept_keeps_the_ai_result_and_upload_time(self):
        submission = self.add()
        uploaded_at = submission.uploaded_at
        self.review(submission, 'accept')
        self.assertEqual(submission.status, Status.SUBMITTED)
        self.assertEqual(submission.uploaded_at, uploaded_at)
        self.assertEqual(submission.validation_result.verdict, 'invalid')
        self.assertEqual(submission.decisions.get().teacher, self.teacher)

    def test_return_needs_a_reason(self):
        submission = self.add()
        response = self.review(submission, 'return')
        self.assertContains(response, 'Tell the student why')
        self.assertEqual(submission.status, Status.NEEDS_REVIEW)
        self.review(submission, 'return', reason='Page 2 is missing')
        self.assertEqual(submission.status, Status.RETURNED)
        self.client.force_login(self.student)
        self.assertContains(self.client.get(self.url), 'Page 2 is missing')

    def test_teacher_can_override_a_wrong_valid_result(self):
        submission = self.add('report.pdf')
        self.review(submission, 'return', reason='Wrong topic')
        self.assertEqual(submission.status, Status.RETURNED)
        self.assertEqual(submission.validation_result.verdict, 'valid')

    def test_a_second_decision_is_refused(self):
        submission = self.add()
        self.review(submission, 'return', reason='No')
        response = self.review(submission, 'accept')
        self.assertContains(response, 'already been dealt with')
        self.assertEqual(submission.status, Status.RETURNED)
        self.assertEqual(ReviewDecision.objects.count(), 1)

    def test_resubmit_by_must_be_in_the_future(self):
        submission = self.add()
        self.review(submission, 'return', reason='No', resubmit_by='2020-01-01T10:00')
        self.assertEqual(submission.status, Status.NEEDS_REVIEW)


class ResubmissionTests(ReviewTestCase):
    def give_back(self, **kwargs):
        submission = self.add()
        services.return_work(submission, self.teacher, 'Fix it', **kwargs)
        return submission

    def test_resubmitting_adds_a_new_attempt(self):
        first = self.give_back()
        self.upload()
        first.refresh_from_db()
        self.assertEqual(first.status, Status.RETURNED)
        second = Submission.objects.get(attempt_number=2)
        self.assertEqual(second.status, Status.SUBMITTED)

    def test_after_the_deadline_only_resubmit_by_reopens_uploading(self):
        self.give_back()
        self.pass_deadline(allow_late=False)
        self.assertContains(self.upload(), 'deadline has passed')
        self.assertEqual(Submission.objects.count(), 1)

        ReviewDecision.objects.update(resubmit_by=timezone.now() + timedelta(days=1))
        self.upload()
        self.assertFalse(Submission.objects.get(attempt_number=2).is_late)

    def test_expired_resubmit_by_blocks_uploading(self):
        self.give_back()
        self.pass_deadline(allow_late=False)
        ReviewDecision.objects.update(resubmit_by=timezone.now() - timedelta(minutes=1))
        self.upload()
        self.assertEqual(Submission.objects.count(), 1)

    def test_late_work_stays_late_when_resubmitted(self):
        self.pass_deadline(allow_late=True)
        self.give_back(resubmit_by=timezone.now() + timedelta(days=1))
        self.upload()
        self.assertTrue(Submission.objects.get(attempt_number=2).is_late)


class DisputeTests(ReviewTestCase):
    def setUp(self):
        super().setUp()
        self.submission = self.add()
        services.return_work(self.submission, self.teacher, 'Fix it')

    def test_dispute_goes_to_the_queue_and_blocks_uploading(self):
        self.send_dispute(self.submission)
        self.assertEqual(self.submission.status, Status.NEEDS_REVIEW)
        self.assertEqual(self.submission.review_reason, 'disputed')
        self.assertIn(self.submission, Submission.objects.waiting_for(self.teacher))
        self.upload()
        self.assertEqual(Submission.objects.count(), 1)

    def test_accepting_a_dispute_makes_the_work_official(self):
        self.send_dispute(self.submission)
        self.review(self.submission, 'accept')
        self.assertEqual(self.submission.status, Status.SUBMITTED)
        self.assertIsNotNone(Dispute.objects.get().resolved_at)
        self.assertEqual(self.submission.decisions.count(), 2)

    def test_only_one_dispute_per_attempt(self):
        self.send_dispute(self.submission)
        services.return_work(self.submission, self.teacher, 'Still no')
        response = self.send_dispute(self.submission)
        self.assertContains(response, 'You cannot dispute this attempt')
        self.assertEqual(self.submission.status, Status.RETURNED)

    def test_cannot_dispute_an_old_attempt_or_someone_elses(self):
        response = self.send_dispute(self.submission, user=self.classmate)
        self.assertEqual(response.status_code, 404)
        self.client.force_login(self.student)
        self.upload()
        self.send_dispute(self.submission)
        self.assertEqual(self.submission.status, Status.RETURNED)
        self.assertFalse(Dispute.objects.exists())

    def test_empty_message_is_refused(self):
        self.send_dispute(self.submission, message='  ')
        self.assertFalse(Dispute.objects.exists())
