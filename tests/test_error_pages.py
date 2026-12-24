import logging
from unittest.mock import patch

from django.test import Client, TestCase
from django.urls import reverse

from accounts.models import User


class ErrorPageTests(TestCase):
    def setUp(self):
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, logging.NOTSET)
        self.student = User.objects.create_user('student')
        self.client.force_login(self.student)

    def test_not_allowed(self):
        response = self.client.get(reverse('teacher_dashboard'))
        self.assertContains(response, "You can't open this page", status_code=403)

    def test_not_found(self):
        response = self.client.get('/no-such-page/')
        self.assertContains(response, 'Page not found', status_code=404)

    def test_expired_form(self):
        client = Client(enforce_csrf_checks=True)
        response = client.post(reverse('login'), {'username': 'a', 'password': 'b'})
        self.assertContains(response, 'Please try that again', status_code=403)

    def test_crash_does_not_reveal_details(self):
        self.client.raise_request_exception = False
        with patch('accounts.views.current_notices', side_effect=RuntimeError('secret')):
            response = self.client.get(reverse('student_dashboard'))
        self.assertContains(response, 'Something went wrong', status_code=500)
        self.assertNotContains(response, 'secret', status_code=500)
