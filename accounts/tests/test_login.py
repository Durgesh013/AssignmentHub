from django.test import TestCase
from django.urls import reverse

from accounts.models import User

PASSWORD = 'a-long-test-password'
PAGES = {
    User.Role.STUDENT: 'student_dashboard',
    User.Role.TEACHER: 'teacher_dashboard',
    User.Role.ADMIN: 'admin_dashboard',
}


class LoginTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        # One user per role. Tests use a temporary database, not the real one.
        for role in User.Role:
            User.objects.create_user(role.value, password=PASSWORD, role=role)

    def log_in(self, username, password=PASSWORD):
        return self.client.post(
            reverse('login'), {'username': username, 'password': password}, follow=True
        )

    def test_each_role_reaches_its_own_dashboard(self):
        for role, page in PAGES.items():
            with self.subTest(role=role):
                self.assertRedirects(self.log_in(role.value), reverse(page))
                self.client.logout()

    def test_wrong_password_shows_error(self):
        response = self.log_in('student', 'wrong')
        self.assertContains(response, 'Please enter a correct username and password')
        self.assertFalse(response.context['user'].is_authenticated)

    def test_inactive_user_cannot_log_in(self):
        User.objects.filter(username='student').update(is_active=False)
        response = self.log_in('student')
        self.assertFalse(response.context['user'].is_authenticated)

    def test_logged_out_visitors_are_sent_to_login(self):
        for page in ['dashboard', *PAGES.values()]:
            with self.subTest(page=page):
                url = reverse(page)
                self.assertRedirects(
                    self.client.get(url), f'{reverse("login")}?next={url}'
                )

    def test_users_cannot_open_another_roles_dashboard(self):
        for role in PAGES:
            self.client.force_login(User.objects.get(username=role.value))
            for page_role, page in PAGES.items():
                with self.subTest(role=role, page=page):
                    expected = 200 if role == page_role else 403
                    self.assertEqual(
                        self.client.get(reverse(page)).status_code, expected
                    )

    def test_logout(self):
        self.client.force_login(User.objects.get(username='student'))
        self.assertRedirects(self.client.post(reverse('logout')), reverse('login'))
        self.assertEqual(self.client.get(reverse('student_dashboard')).status_code, 302)


class UserTests(TestCase):
    def test_new_users_are_students_by_default(self):
        self.assertEqual(User.objects.create_user('new').role, User.Role.STUDENT)

    def test_superuser_is_an_administrator(self):
        user = User.objects.create_superuser('boss', password=PASSWORD)
        self.assertEqual(user.role, User.Role.ADMIN)

    def test_administrator_can_add_a_teacher(self):
        self.client.force_login(User.objects.create_superuser('boss', password=PASSWORD))
        self.client.post(
            reverse('admin:accounts_user_add'),
            {
                'username': 'teacher1',
                'usable_password': 'true',
                'password1': PASSWORD,
                'password2': PASSWORD,
                'role': 'teacher',
            },
        )
        teacher = User.objects.get(username='teacher1')
        self.assertEqual(teacher.role, User.Role.TEACHER)
        self.assertTrue(teacher.check_password(PASSWORD))
