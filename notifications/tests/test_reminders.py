import logging
from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from django.core import mail
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from assignments.models import Assignment
from notifications.models import Notification
from notifications.services import send_reminders
from submissions import services
from submissions.models import Submission
from submissions.tests.test_upload import SubmissionTestCase, make_pdf


class ReminderTests(SubmissionTestCase):
    def setUp(self):
        super().setUp()
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, logging.NOTSET)
        User.objects.filter(pk=self.student.pk).update(email='student@example.com')
        self.dashboard = reverse('student_dashboard')

    def due_in(self, **time):
        Assignment.objects.update(deadline=timezone.now() + timedelta(**time))
        self.assignment.refresh_from_db()

    def reminded(self):
        return sorted(Notification.objects.values_list('user__username', 'kind'))

    def test_timing(self):
        for time, expected in [
            ({'hours': 73}, []),
            ({'hours': 71}, ['due_72h', 'due_72h']),
            ({'hours': 23}, ['due_24h', 'due_24h']),
            ({'hours': -1}, []),
        ]:
            with self.subTest(time=time):
                Notification.objects.all().delete()
                self.due_in(**time)
                send_reminders()
                self.assertEqual([kind for _, kind in self.reminded()], expected)

    def test_running_twice_sends_nothing_twice(self):
        self.assertEqual(send_reminders(), (2, 1, 0))
        self.assertEqual(send_reminders(), (0, 0, 0))
        self.assertEqual(len(mail.outbox), 1)

    def test_both_reminders_are_sent_as_the_deadline_gets_closer(self):
        self.due_in(hours=60)
        send_reminders()
        send_reminders(now=self.assignment.deadline - timedelta(hours=10))
        kinds = [kind for name, kind in self.reminded() if name == 'student']
        self.assertEqual(kinds, ['due_24h', 'due_72h'])
        # The dashboard shows only the newest one.
        self.assertEqual(len(self.client.get(self.dashboard).context['notices']), 1)

    def test_students_who_have_uploaded_are_not_reminded(self):
        services.submit(self.assignment, self.student, make_pdf())
        send_reminders()
        self.assertEqual(self.reminded(), [('classmate', 'due_24h')])

    def test_drafts_and_inactive_students_are_skipped(self):
        User.objects.filter(pk=self.classmate.pk).update(is_active=False)
        Assignment.objects.update(is_published=False)
        send_reminders()
        self.assertEqual(self.reminded(), [])
        Assignment.objects.update(is_published=True)
        send_reminders()
        self.assertEqual(self.reminded(), [('student', 'due_24h')])

    def test_returned_work_uses_the_resubmit_by_time(self):
        submission = services.submit(self.assignment, self.student, make_pdf())
        self.due_in(hours=-1)
        resubmit_by = timezone.now() + timedelta(hours=48)
        services.return_work(submission, self.teacher, 'Fix it', resubmit_by)
        send_reminders()
        self.assertEqual(self.reminded(), [('student', 'due_72h')])
        self.assertEqual(Notification.objects.get().due_at, resubmit_by)
        self.assertEqual(len(self.client.get(self.dashboard).context['notices']), 1)

    def test_changed_deadline_hides_the_old_reminder_and_allows_a_new_one(self):
        send_reminders()
        self.due_in(hours=50)
        self.assertEqual(self.client.get(self.dashboard).context['notices'], [])
        send_reminders()
        self.assertEqual(len(self.client.get(self.dashboard).context['notices']), 1)

    def test_email_content(self):
        send_reminders()
        email = mail.outbox[0]
        self.assertEqual(email.to, ['student@example.com'])
        self.assertIn('Loops report', email.subject)
        self.assertIn(self.url, email.body)

    def test_failed_email_is_tried_again(self):
        with patch('notifications.services.send_mail', side_effect=OSError):
            self.assertEqual(send_reminders(), (2, 0, 1))
        self.assertEqual(send_reminders(), (0, 1, 0))

    def test_command(self):
        output = StringIO()
        call_command('send_reminders', stdout=output)
        self.assertIn('2 new reminder(s), 1 email(s) sent.', output.getvalue())


class DashboardNoticeTests(SubmissionTestCase):
    def setUp(self):
        super().setUp()
        send_reminders()
        self.dashboard = reverse('student_dashboard')

    def test_notice_disappears_after_uploading(self):
        self.assertContains(self.client.get(self.dashboard), 'Due within 24 hours')
        self.upload()
        self.assertEqual(Submission.objects.count(), 1)
        self.assertNotContains(self.client.get(self.dashboard), 'Due within 24 hours')

    def test_only_the_owner_can_dismiss_a_notice(self):
        notice = self.student.notifications.get()
        url = reverse('dismiss_notice', args=[notice.pk])
        self.client.force_login(self.classmate)
        self.assertEqual(self.client.post(url).status_code, 404)
        self.client.force_login(self.student)
        self.client.post(url)
        self.assertNotContains(self.client.get(self.dashboard), 'Due within 24 hours')
        self.client.force_login(self.classmate)
        self.assertContains(self.client.get(self.dashboard), 'Due within 24 hours')
