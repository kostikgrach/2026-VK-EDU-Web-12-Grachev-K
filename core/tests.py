from django.contrib.auth import get_user_model
from django.test import RequestFactory, SimpleTestCase, TestCase
from django.urls import reverse

from .utils import paginate


class PaginationTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.objects = list(range(25))

    def test_default_page_and_custom_page_size(self):
        page = paginate(self.objects, self.factory.get("/"), per_page=7)
        self.assertEqual(list(page), list(range(7)))
        self.assertEqual(page.paginator.num_pages, 4)

    def test_second_page_has_different_objects(self):
        page = paginate(self.objects, self.factory.get("/", {"page": "2"}))
        self.assertEqual(page.number, 2)
        self.assertEqual(list(page), list(range(10, 20)))

    def test_invalid_page_numbers_fall_back_to_first_page(self):
        for value in ("", "abc", "1.5", "0", "-2", "999999", "9" * 5000):
            with self.subTest(value=value[:20]):
                page = paginate(self.objects, self.factory.get("/", {"page": value}))
                self.assertEqual(page.number, 1)
                self.assertEqual(list(page), list(range(10)))

    def test_empty_list_has_an_empty_first_page(self):
        page = paginate([], self.factory.get("/", {"page": "2"}))
        self.assertEqual(page.number, 1)
        self.assertEqual(list(page), [])


class UserPageTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='Константин')

    def test_forms_use_shared_layout_and_namespaced_templates(self):
        for name in ("login", "signup", "profile"):
            with self.subTest(name=name):
                if name == 'profile':
                    self.client.force_login(self.user)
                response = self.client.get(reverse(f"core:{name}"))
                self.assertEqual(response.status_code, 200)
                self.assertTemplateUsed(response, f"core/{name}.html")
                self.assertTemplateUsed(response, "base.html")
                self.assertContains(response, 'name="csrfmiddlewaretoken"')

    def test_profile_shows_authorized_user(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("core:profile"))
        self.assertContains(response, 'class="user-auth"')
        self.assertContains(response, "Константин")
        self.assertNotContains(response, 'class="auth-links"')

    def test_login_shows_guest_layout(self):
        response = self.client.get(reverse("core:login"))
        self.assertContains(response, 'class="auth-links"')
