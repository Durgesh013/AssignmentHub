"""Checks who can open every page. A new page must be added here to pass."""

from django.urls import get_resolver, reverse

from accounts.models import User
from notifications.services import send_reminders
from submissions import services
from submissions.tests.test_upload import SubmissionTestCase, make_pdf

EVERYONE = {'student', 'classmate', 'outsider', 'teacher', 'other_teacher', 'admin'}
STUDENTS = {'student', 'classmate', 'outsider'}
TEACHERS = {'teacher', 'other_teacher'}
CLASS = {'student', 'classmate'}

# Page name: (method, which object's id it needs, who is allowed in)
PAGES = {
    'dashboard': ('get', None, EVERYONE),
    'student_dashboard': ('get', None, STUDENTS),
    'teacher_dashboard': ('get', None, TEACHERS),
    'admin_dashboard': ('get', None, {'admin'}),
    'create_assignment': ('get', None, TEACHERS),
    'teacher_assignment': ('get', 'assignment', {'teacher'}),
    'edit_assignment': ('get', 'assignment', {'teacher'}),
    'publish_assignment': ('post', 'assignment', {'teacher'}),
    'student_assignment': ('get', 'assignment', CLASS),
    'question_file': ('get', 'assignment', CLASS | {'teacher'}),
    'submission_file': ('get', 'submission', {'student', 'teacher'}),
    'review_queue': ('get', None, TEACHERS),
    'review_submission': ('get', 'submission', {'teacher'}),
    'dispute_submission': ('post', 'submission', {'student'}),
    'grade_submission': ('get', 'submission', {'teacher'}),
    'publish_marks': ('post', 'assignment', {'teacher'}),
    'export_marks': ('get', 'assignment', {'teacher'}),
    'student_marks': ('get', None, STUDENTS),
    'dismiss_notice': ('post', 'notice', {'student'}),
}
# These two are for logged-out people, or do nothing private.
OPEN_PAGES = {'login', 'logout'}


class AccessTests(SubmissionTestCase):
    def setUp(self):
        super().setUp()
        self.users = {
            'student': self.student,
            'classmate': self.classmate,
            'outsider': User.objects.create_user('outsider'),
            'teacher': self.teacher,
            'other_teacher': self.other_teacher,
            'admin': User.objects.create_user('admin', role=User.Role.ADMIN),
        }
        self.assignment.question_pdf.save('q.pdf', make_pdf())
        send_reminders()
        submission = services.submit(self.assignment, self.student, make_pdf())
        self.ids = {
            'assignment': self.assignment.pk,
            'submission': submission.pk,
            'notice': self.student.notifications.get().pk,
        }

    def open(self, page):
        method, needs, _ = PAGES[page]
        url = reverse(page, args=[self.ids[needs]] if needs else [])
        response = getattr(self.client, method)(url)
        response.close()
        return url, response

    def test_every_page_is_listed_here(self):
        names = {
            pattern.name
            for group in get_resolver().url_patterns
            if getattr(group, 'app_name', None) != 'admin'
            for pattern in group.url_patterns
        }
        self.assertEqual(names, set(PAGES) | OPEN_PAGES)

    def test_each_page_lets_in_only_the_right_people(self):
        for page, (_, _, allowed) in PAGES.items():
            for name, user in self.users.items():
                with self.subTest(page=page, user=name):
                    self.client.force_login(user)
                    _, response = self.open(page)
                    if name in allowed:
                        self.assertIn(response.status_code, (200, 302))
                    else:
                        self.assertIn(response.status_code, (403, 404))

    def test_logged_out_people_are_always_sent_to_login(self):
        self.client.logout()
        for page in PAGES:
            with self.subTest(page=page):
                url, response = self.open(page)
                self.assertRedirects(response, f'{reverse("login")}?next={url}')
