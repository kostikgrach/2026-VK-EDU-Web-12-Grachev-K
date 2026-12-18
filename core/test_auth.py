from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings

from .models import Profile

User = get_user_model()
PASSWORD = 'Neuro!orbit-84-purple'


def picture(name='portrait.png', format='PNG'):
    output = BytesIO()
    Image.new('RGB', (8, 8), 'green').save(output, format)
    return SimpleUploadedFile(name, output.getvalue(), content_type='image/png')


class AuthTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user('existing', email='old@example.com', password=PASSWORD)
        Profile.objects.create(user=cls.user)

    def setUp(self):
        temporary = TemporaryDirectory(prefix='forum-avatars-')
        self.addCleanup(temporary.cleanup)
        self.media = temporary.name
        override = override_settings(MEDIA_ROOT=self.media)
        override.enable()
        self.addCleanup(override.disable)

    def signup_data(self, **overrides):
        return {'username': 'new-person', 'email': 'new@example.com', 'first_name': 'Анна',
                'password1': PASSWORD, 'password2': PASSWORD, **overrides}

    def test_signup_creates_user_profile_and_session(self):
        response = self.client.post('/signup/', self.signup_data(avatar=picture(), is_superuser='on'))
        self.assertRedirects(response, '/')
        user = User.objects.get(username='new-person')
        self.assertTrue(user.check_password(PASSWORD))
        self.assertEqual(user.first_name, 'Анна')
        self.assertTrue(Profile.objects.filter(user=user).exists())
        self.assertFalse(user.is_superuser or user.is_staff)
        self.assertEqual(int(self.client.session['_auth_user_id']), user.pk)
        self.assertRegex(user.profile.avatar.name, r'^avatars/[0-9a-f]{32}\.png$')
        self.assertTrue((Path(self.media) / user.profile.avatar.name).exists())

    def test_weak_password_and_invalid_signup_keep_other_fields(self):
        response = self.client.post('/signup/', self.signup_data(password1='123', password2='123'))
        self.assertEqual(response.status_code, 200)
        self.assertIn('password2', response.context['form'].errors)
        self.assertEqual(response.context['form']['username'].value(), 'new-person')
        self.assertEqual(response.context['form']['email'].value(), 'new@example.com')
        self.assertFalse(User.objects.filter(username='new-person').exists())
        duplicate = self.client.post('/signup/', self.signup_data(username='existing'))
        self.assertIn('username', duplicate.context['form'].errors)

    def test_login_safe_next_and_external_redirect_rejection(self):
        for destination, expected in [('/hot/?page=2', '/hot/?page=2'), ('https://evil.example/', '/'),
                                      ('//evil.example/', '/'), ('/\\evil.example/', '/')]:
            self.client.logout()
            response = self.client.post('/login/?next=' + destination, {'username': 'existing', 'password': PASSWORD, 'next': destination})
            self.assertEqual(response.status_code, 302)
            self.assertEqual(response.url, expected)

    def test_invalid_login_preserves_username_and_next(self):
        response = self.client.post('/login/?next=/hot/', {'username': 'existing', 'password': 'wrong', 'next': '/hot/'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Неверный логин или пароль')
        self.assertEqual(response.context['form']['username'].value(), 'existing')
        self.assertEqual(response.context['next'], '/hot/')

    def test_logout_is_post_only_and_returns_to_current_page(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get('/logout/').status_code, 405)
        self.assertIn('_auth_user_id', self.client.session)
        response = self.client.post('/logout/', {'next': '/hot/?q=RAG&page=2'})
        self.assertEqual(response.url, '/hot/?q=RAG&page=2')
        self.assertNotIn('_auth_user_id', self.client.session)
        self.client.force_login(self.user)
        self.assertEqual(self.client.post('/logout/', {'next': 'https://evil.example'}).url, '/')

    def test_profile_requires_login_and_is_prefilled(self):
        self.assertRedirects(self.client.get('/profile/'), '/login/?next=/profile/')
        self.client.force_login(self.user)
        form = self.client.get('/profile/').context['form']
        self.assertEqual(form['username'].value(), 'existing')
        self.assertEqual(form['email'].value(), 'old@example.com')

    def test_profile_updates_only_current_user_and_displays_avatar(self):
        self.client.force_login(self.user)
        response = self.client.post('/profile/', {'username': 'renamed', 'email': 'new@example.com',
                                    'avatar': picture(), 'is_staff': 'on'}, follow=True)
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, 'renamed')
        self.assertFalse(self.user.is_staff)
        avatar = self.user.profile.avatar
        self.assertRegex(avatar.name, r'^avatars/[0-9a-f]{32}\.png$')
        self.assertContains(response, avatar.url)
        # Submitting without a replacement keeps the existing file reference.
        self.client.post('/profile/', {'username': 'renamed', 'email': 'new@example.com'})
        self.user.profile.refresh_from_db()
        self.assertEqual(self.user.profile.avatar.name, avatar.name)

    def test_profile_can_create_missing_legacy_profile(self):
        self.user.profile.delete()
        self.client.force_login(self.user)
        self.assertEqual(self.client.get('/profile/').status_code, 200)
        self.assertFalse(Profile.objects.filter(user=self.user).exists())
        self.assertEqual(self.client.post('/profile/', {'username': 'existing', 'email': 'old@example.com'}).status_code, 302)
        self.assertTrue(Profile.objects.filter(user=self.user).exists())

    def test_avatar_invalid_format_extension_and_size_are_rejected(self):
        self.client.force_login(self.user)
        files = [SimpleUploadedFile('bad.png', b'not an image', content_type='image/png'),
                 picture('bad.txt'), picture('bad.png', 'GIF'),
                 SimpleUploadedFile('huge.png', b'x' * (2 * 1024 * 1024 + 1), content_type='image/png')]
        for uploaded in files:
            with self.subTest(name=uploaded.name):
                response = self.client.post('/profile/', {'username': 'existing', 'email': 'old@example.com', 'avatar': uploaded})
                self.assertIn('avatar', response.context['form'].errors)
                self.assertFalse(list(Path(self.media).rglob('*.*')))

    def test_duplicate_nickname_preserves_data_without_saving(self):
        User.objects.create_user('taken')
        self.client.force_login(self.user)
        response = self.client.post('/profile/', {'username': 'taken', 'email': 'entered@example.com'})
        self.assertIn('username', response.context['form'].errors)
        self.assertEqual(response.context['form']['email'].value(), 'entered@example.com')
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, 'old@example.com')

    def test_forms_require_csrf(self):
        client = Client(enforce_csrf_checks=True)
        for path in ('/login/', '/signup/'):
            self.assertEqual(client.post(path, self.signup_data()).status_code, 403)
        client.force_login(self.user)
        self.assertEqual(client.post('/profile/', {'username': 'existing', 'email': 'old@example.com'}).status_code, 403)
        self.assertEqual(client.post('/logout/').status_code, 403)
