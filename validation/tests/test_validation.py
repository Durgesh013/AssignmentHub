import logging
from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.test import SimpleTestCase
from django.utils import timezone

from submissions import services
from submissions.models import Submission
from submissions.tests.test_upload import SubmissionTestCase, make_pdf
from validation.base import Opinion, Verdict
from validation.models import ValidationResult

Status = Submission.Status
Reason = Submission.ReviewReason
VALIDATE = 'validation.simulated.SimulatedValidator.validate'


class DecisionTests(SimpleTestCase):
    def test_every_verdict_and_the_confidence_boundary(self):
        for verdict, confidence, expected in [
            (Verdict.VALID, 1.0, (Status.SUBMITTED, '')),
            (Verdict.VALID, 0.80, (Status.SUBMITTED, '')),
            (Verdict.VALID, 0.79, (Status.NEEDS_REVIEW, Reason.LOW_CONFIDENCE)),
            (Verdict.UNCERTAIN, 0.99, (Status.NEEDS_REVIEW, Reason.AI_UNCERTAIN)),
            (Verdict.INVALID, 0.99, (Status.NEEDS_REVIEW, Reason.AI_INVALID)),
        ]:
            with self.subTest(verdict=verdict, confidence=confidence):
                self.assertEqual(
                    services.decide(Opinion(verdict, confidence, '')), expected
                )

    def test_nonsense_from_a_validator_is_refused(self):
        for verdict, confidence in [
            ('valid', 1.5),
            ('valid', -1),
            ('valid', float('nan')),
            ('perfect', 0.9),
        ]:
            with self.subTest(verdict=verdict, confidence=confidence):
                with self.assertRaises(ValueError):
                    Opinion(verdict, confidence, '')


class CheckTests(SubmissionTestCase):
    def setUp(self):
        super().setUp()
        self.assignment.criteria.create(description='Has a title')
        self.assignment.criteria.create(description='Has a conclusion')
        # Hide the expected error messages while these tests run.
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, logging.NOTSET)

    def test_each_simulated_case(self):
        for name, status, reason, first_outcome in [
            ('report.pdf', Status.SUBMITTED, '', 'passed'),
            ('SIM_INVALID.pdf', Status.NEEDS_REVIEW, Reason.AI_INVALID, 'failed'),
            ('sim_uncertain.pdf', Status.NEEDS_REVIEW, Reason.AI_UNCERTAIN, 'unsure'),
            ('sim_lowconf.pdf', Status.NEEDS_REVIEW, Reason.LOW_CONFIDENCE, 'passed'),
        ]:
            with self.subTest(name=name):
                Submission.objects.all().delete()
                response = self.upload(make_pdf(name))
                submission = Submission.objects.get()
                self.assertEqual(submission.status, status)
                self.assertEqual(submission.review_reason, reason)
                outcomes = submission.validation_result.criteria.values_list(
                    'criterion', 'outcome'
                )
                self.assertEqual(
                    list(outcomes),
                    [('Has a title', first_outcome), ('Has a conclusion', 'passed')],
                )
                self.assertContains(response, 'SIMULATED: not a real AI check')
                self.assertContains(response, submission.validation_result.explanation)

    def test_crash_keeps_the_work_and_asks_a_teacher(self):
        response = self.upload(make_pdf('sim_error.pdf'))
        submission = Submission.objects.get()
        self.assertEqual(submission.status, Status.NEEDS_REVIEW)
        self.assertEqual(submission.review_reason, Reason.CHECK_FAILED)
        self.assertFalse(ValidationResult.objects.exists())
        self.assertEqual(len(self.saved_files()), 1)
        self.assertContains(response, 'could not finish')

    def test_failure_while_saving_leaves_no_half_saved_result(self):
        with patch(
            'validation.services.CriterionResult.objects.bulk_create',
            side_effect=RuntimeError,
        ):
            self.upload()
        self.assertEqual(Submission.objects.get().review_reason, Reason.CHECK_FAILED)
        self.assertFalse(ValidationResult.objects.exists())

    def test_check_never_overwrites_a_finished_submission(self):
        self.upload()
        submission = Submission.objects.get()
        services.check(submission)  # a second check cannot save another result
        submission.refresh_from_db()
        self.assertEqual(submission.status, Status.SUBMITTED)

    def test_changing_a_criterion_later_does_not_change_old_results(self):
        self.upload()
        self.assignment.criteria.update(description='Something new')
        result = Submission.objects.get().validation_result
        self.assertEqual(result.criteria.first().criterion, 'Has a title')

    def test_check_waiting_finishes_only_older_stuck_submissions(self):
        with patch('submissions.services.check'):
            self.upload()
        call_command('check_waiting', stdout=StringIO())
        self.assertEqual(Submission.objects.get().status, Status.CHECKING)

        Submission.objects.update(uploaded_at=timezone.now() - timedelta(minutes=5))
        call_command('check_waiting', stdout=StringIO())
        self.assertEqual(Submission.objects.get().status, Status.SUBMITTED)
