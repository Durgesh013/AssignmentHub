import tempfile
from pathlib import Path

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse

from assignments.models import Assignment
from submissions.tests.test_upload import make_pdf

from .test_assignments import AssignmentTestCase


class QuestionPdfTests(AssignmentTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.media = Path(folder.name)
        settings = override_settings(MEDIA_ROOT=folder.name)
        settings.enable()
        self.addCleanup(settings.disable)
        self.client.force_login(self.teacher)

    def create(self, **changes):
        return self.client.post(reverse('create_assignment'), self.form_data(**changes))

    def edit(self, assignment, **changes):
        data = self.form_data(
            **{
                'criteria-INITIAL_FORMS': 1,
                'criteria-0-id': assignment.criteria.get().pk,
            }
            | changes
        )
        url = reverse('edit_assignment', args=[assignment.pk])
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(url, data)
        self.assertEqual(response.status_code, 302)
        assignment.refresh_from_db()

    def saved_files(self):
        return [path for path in self.media.rglob('*') if path.is_file()]

    def create_with_pdf(self):
        self.create(question_pdf=make_pdf('questions.pdf'))
        return Assignment.objects.get()

    def test_draft_can_be_saved_without_a_pdf(self):
        self.create()
        assignment = Assignment.objects.get()
        self.assertFalse(assignment.question_pdf)
        page = self.client.get(reverse('teacher_assignment', args=[assignment.pk]))
        self.assertNotContains(page, 'Questions</h2>')
        file_url = reverse('question_file', args=[assignment.pk])
        self.assertEqual(self.client.get(file_url).status_code, 404)

    def test_bad_pdf_is_rejected(self):
        response = self.create(question_pdf=SimpleUploadedFile('q.pdf', b'not a pdf'))
        self.assertContains(response, 'not a readable PDF')
        self.assertFalse(Assignment.objects.exists())
        self.assertEqual(self.saved_files(), [])

    def test_only_the_right_people_can_open_it(self):
        assignment = self.create_with_pdf()
        url = reverse('question_file', args=[assignment.pk])
        for published, user, status in [
            (False, self.teacher, 200),
            (False, self.student, 404),
            (True, self.student, 200),
            (True, self.other_student, 404),
            (True, self.other_teacher, 404),
        ]:
            with self.subTest(published=published, user=user.username):
                Assignment.objects.update(is_published=published)
                self.client.force_login(user)
                response = self.client.get(url)
                self.assertEqual(response.status_code, status)
                if status == 200:
                    self.assertTrue(b''.join(response).startswith(b'%PDF-'))

    def test_student_page_shows_the_link(self):
        assignment = self.create_with_pdf()
        Assignment.objects.update(is_published=True)
        self.client.force_login(self.student)
        page = self.client.get(reverse('student_assignment', args=[assignment.pk]))
        self.assertContains(page, 'Open questions.pdf')

    def test_editing_other_fields_keeps_the_pdf(self):
        assignment = self.create_with_pdf()
        old_name = assignment.question_pdf.name
        self.edit(assignment, title='New title')
        self.assertEqual(assignment.title, 'New title')
        self.assertEqual(assignment.question_pdf.name, old_name)
        self.assertEqual(assignment.question_filename, 'questions.pdf')
        self.assertEqual(len(self.saved_files()), 1)

    def test_replacing_the_pdf_deletes_the_old_file(self):
        assignment = self.create_with_pdf()
        old_name = assignment.question_pdf.name
        self.edit(assignment, question_pdf=make_pdf('version2.pdf'))
        self.assertEqual(assignment.question_filename, 'version2.pdf')
        self.assertNotEqual(assignment.question_pdf.name, old_name)
        self.assertEqual(len(self.saved_files()), 1)

    def test_instructions_start_with_a_message_and_can_be_changed(self):
        page = self.client.get(reverse('create_assignment'))
        self.assertContains(page, 'Answer all the questions in the PDF.')
        self.create(instructions='Answer any five.')
        self.assertEqual(Assignment.objects.get().instructions, 'Answer any five.')

    def test_instructions_can_be_left_empty(self):
        self.create(instructions='')
        assignment = Assignment.objects.get()
        self.assertEqual(assignment.instructions, '')
        page = self.client.get(reverse('teacher_assignment', args=[assignment.pk]))
        self.assertNotContains(page, 'Instructions</h2>')

    def test_published_assignment_keeps_its_pdf(self):
        assignment = self.create_with_pdf()
        Assignment.objects.update(is_published=True)
        url = reverse('edit_assignment', args=[assignment.pk])
        self.assertNotContains(self.client.get(url), 'Remove the current PDF')
        self.edit(assignment, remove_question_pdf='on')
        self.assertTrue(assignment.question_pdf)

    def test_removing_the_pdf_from_a_draft(self):
        assignment = self.create_with_pdf()
        self.edit(assignment, remove_question_pdf='on')
        self.assertFalse(assignment.question_pdf)
        self.assertEqual(assignment.question_filename, '')
        self.assertEqual(self.saved_files(), [])
