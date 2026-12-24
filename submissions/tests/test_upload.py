import tempfile
from datetime import timedelta
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from pypdf import PdfWriter

from academics.models import ClassGroup, Enrollment, Subject, TeachingAssignment
from accounts.models import User
from assignments.models import Assignment
from submissions import services
from submissions.models import Submission


def make_pdf(name='report.pdf', password=None, pages=1):
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=200, height=200)
    if password:
        writer.encrypt(password)
    data = BytesIO()
    writer.write(data)
    return SimpleUploadedFile(name, data.getvalue(), content_type='application/pdf')


class SubmissionTestCase(TestCase):
    def setUp(self):
        # Save test uploads in a temporary folder, not the real media folder.
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.media = Path(folder.name)
        settings = override_settings(MEDIA_ROOT=folder.name)
        settings.enable()
        self.addCleanup(settings.disable)

        self.teacher = User.objects.create_user('teacher', role=User.Role.TEACHER)
        self.other_teacher = User.objects.create_user('teacher2', role=User.Role.TEACHER)
        self.student = User.objects.create_user('student')
        self.classmate = User.objects.create_user('classmate')
        group = ClassGroup.objects.create(name='A', academic_year='2026-27')
        for student in (self.student, self.classmate):
            Enrollment.objects.create(student=student, class_group=group)
        self.assignment = Assignment.objects.create(
            teaching_assignment=TeachingAssignment.objects.create(
                class_group=group,
                subject=Subject.objects.create(name='Python', code='PY'),
                teacher=self.teacher,
            ),
            title='Loops report',
            instructions='Write about loops.',
            deadline=timezone.now() + timedelta(days=1),
            max_marks=20,
            is_published=True,
        )
        self.url = reverse('student_assignment', args=[self.assignment.pk])
        self.client.force_login(self.student)

    def upload(self, pdf=None):
        return self.client.post(self.url, {'pdf': pdf or make_pdf()}, follow=True)

    def pass_deadline(self, allow_late):
        self.assignment.deadline = timezone.now() - timedelta(hours=1)
        self.assignment.allow_late = allow_late
        self.assignment.save()

    def saved_files(self):
        return [path for path in self.media.rglob('*') if path.is_file()]


class FileCheckTests(SubmissionTestCase):
    def test_good_pdf_is_saved_completely(self):
        pdf = make_pdf('My report.PDF')
        content = pdf.read()
        pdf.seek(0)
        self.assertContains(self.upload(pdf), 'Your PDF was uploaded')
        submission = Submission.objects.get()
        self.assertEqual(submission.student, self.student)
        self.assertEqual(submission.attempt_number, 1)
        self.assertEqual(submission.original_filename, 'My report.PDF')
        self.assertEqual(submission.status, Submission.Status.SUBMITTED)
        self.assertFalse(submission.is_late)
        with submission.pdf.open('rb') as saved:
            self.assertEqual(saved.read(), content)

    def test_bad_files_are_rejected(self):
        bad_files = [
            (SimpleUploadedFile('notes.txt', make_pdf().read()), 'Please upload a PDF'),
            (SimpleUploadedFile('fake.pdf', b'just some text'), 'not a readable PDF'),
            (SimpleUploadedFile('broken.pdf', b'%PDF-1.7 broken'), 'not a readable PDF'),
            (SimpleUploadedFile('empty.pdf', b''), 'empty'),
            (make_pdf(password='secret'), 'locked'),
            (make_pdf(pages=0), 'no pages'),
        ]
        for file, message in bad_files:
            with self.subTest(file=file.name, message=message):
                self.assertContains(self.upload(file), message)
        self.assertFalse(Submission.objects.exists())
        self.assertEqual(self.saved_files(), [])

    def test_oversized_file_is_rejected(self):
        with patch('assignments.pdf_checks.MAX_PDF_MB', 0):
            self.assertContains(self.upload(), 'too big')
        self.assertFalse(Submission.objects.exists())


class UploadRuleTests(SubmissionTestCase):
    def test_second_upload_is_blocked_until_work_is_returned(self):
        self.upload()
        self.assertContains(self.upload(), 'already uploaded')
        self.assertEqual(Submission.objects.count(), 1)

        Submission.objects.update(status=Submission.Status.RETURNED)
        self.upload()
        attempts = Submission.objects.values_list('attempt_number', flat=True)
        self.assertEqual(list(attempts), [2, 1])

    def test_late_upload_is_blocked_when_not_allowed(self):
        self.pass_deadline(allow_late=False)
        self.assertContains(self.upload(), 'late submissions are not allowed')
        self.assertFalse(Submission.objects.exists())

    def test_late_upload_is_labelled_when_allowed(self):
        self.pass_deadline(allow_late=True)
        self.assertContains(self.upload(), '>Late</span>')
        self.assertTrue(Submission.objects.get().is_late)

    def test_double_click_keeps_one_attempt_and_one_file(self):
        self.upload()
        # Pretend the second request looked before the first one was saved.
        with patch('submissions.services.upload_block_reason', return_value=None):
            with patch('django.db.models.query.QuerySet.first', return_value=None):
                with self.assertRaises(services.SubmissionNotAllowed):
                    services.submit(self.assignment, self.student, make_pdf())
        self.assertEqual(Submission.objects.count(), 1)
        self.assertEqual(len(self.saved_files()), 1)

    def test_cannot_upload_to_hidden_assignment(self):
        self.assignment.is_published = False
        self.assignment.save()
        self.assertEqual(self.upload().status_code, 404)
        self.assertFalse(Submission.objects.exists())

    def test_dashboard_shows_upload_status(self):
        dashboard = reverse('student_dashboard')
        self.assertContains(self.client.get(dashboard), 'Not uploaded')
        self.upload()
        self.assertContains(self.client.get(dashboard), 'Officially submitted')


class PrivateFileTests(SubmissionTestCase):
    def setUp(self):
        super().setUp()
        self.upload()
        self.file_url = reverse('submission_file', args=[Submission.objects.get().pk])

    def test_only_the_student_and_their_teacher_can_open_the_file(self):
        for user, status in [
            (self.student, 200),
            (self.teacher, 200),
            (self.classmate, 404),
            (self.other_teacher, 404),
        ]:
            with self.subTest(user=user.username):
                self.client.force_login(user)
                response = self.client.get(self.file_url)
                self.assertEqual(response.status_code, status)
                if status == 200:
                    self.assertTrue(b''.join(response).startswith(b'%PDF-'))
                    self.assertIn('no-store', response['Cache-Control'])

    def test_logged_out_visitor_is_sent_to_login(self):
        self.client.logout()
        response = self.client.get(self.file_url)
        self.assertRedirects(response, f'{reverse("login")}?next={self.file_url}')

    def test_file_has_no_public_address(self):
        path = Submission.objects.get().pdf.name
        for url in (f'/media/{path}', f'/{path}'):
            self.assertEqual(self.client.get(url).status_code, 404)

    def test_classmate_does_not_see_the_upload(self):
        self.client.force_login(self.classmate)
        self.assertNotContains(self.client.get(self.url), 'report.pdf')
