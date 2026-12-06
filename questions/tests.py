from html.parser import HTMLParser
from urllib.parse import unquote, urlsplit

from django.contrib.staticfiles import finders
from django.test import SimpleTestCase
from django.urls import resolve, reverse

from .data import ANSWERS, QUESTIONS


class References(HTMLParser):
    def __init__(self):
        super().__init__()
        self.references = []

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key in ("src", "href", "action") and value:
                self.references.append(value)


class ForumViewsTests(SimpleTestCase):
    def test_all_required_routes_have_separate_templates(self):
        pages = [
            ("questions:index", (), "/", "questions/index.html"),
            ("questions:hot", (), "/hot/", "questions/hot.html"),
            ("questions:tag", ("rag",), "/tag/rag/", "questions/tag.html"),
            ("questions:question", (35,), "/question/35/", "questions/question.html"),
            ("questions:ask", (), "/ask/", "questions/ask.html"),
            ("core:login", (), "/login/", "core/login.html"),
            ("core:signup", (), "/signup/", "core/signup.html"),
            ("core:profile", (), "/profile/", "core/profile.html"),
        ]
        for name, args, path, template in pages:
            with self.subTest(path=path):
                self.assertEqual(reverse(name, args=args), path)
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertTemplateUsed(response, template)
                self.assertTemplateUsed(response, "base.html")
                parser = References()
                parser.feed(response.content.decode())
                for reference in parser.references:
                    parsed = urlsplit(reference)
                    self.assertFalse(parsed.scheme, reference)
                    if parsed.path.startswith("/static/"):
                        self.assertIsNotNone(finders.find(unquote(parsed.path[8:])), reference)
                    elif parsed.path:
                        resolve(unquote(parsed.path))

    def test_new_questions_sorted_by_creation_order(self):
        response = self.client.get(reverse("questions:index"))
        page = response.context["page_obj"]
        self.assertEqual([item["id"] for item in page], list(range(45, 35, -1)))
        self.assertEqual(page.paginator.count, len(QUESTIONS))

    def test_hot_questions_sorted_by_rating(self):
        response = self.client.get(reverse("questions:hot"))
        expected = sorted(QUESTIONS, key=lambda item: (item["votes"], item["id"]), reverse=True)
        self.assertEqual(list(response.context["page_obj"]), expected[:10])

    def test_tag_filters_exactly_and_sorts_by_rating(self):
        for tag in ("rag", "промпты"):
            with self.subTest(tag=tag):
                response = self.client.get(reverse("questions:tag", args=[tag]))
                page = response.context["page_obj"]
                self.assertTrue(all(tag in item["tags"] for item in page))
                expected = sorted(
                    [item for item in QUESTIONS if tag in item["tags"]],
                    key=lambda item: (item["votes"], item["id"]), reverse=True,
                )
                self.assertEqual(list(page), expected[:10])

    def test_next_page_keeps_search_query(self):
        response = self.client.get(reverse("questions:index"), {"q": "как"})
        self.assertContains(response, '?page=2&amp;q=%D0%BA%D0%B0%D0%BA')
        second = self.client.get(reverse("questions:index"), {"q": "как", "page": 2})
        first_ids = {item["id"] for item in response.context["page_obj"]}
        second_ids = {item["id"] for item in second.context["page_obj"]}
        self.assertTrue(second_ids)
        self.assertFalse(first_ids & second_ids)

    def test_no_search_results_and_unknown_tag_are_empty(self):
        for path in (reverse("questions:index") + "?q=несуществующаяфраза", reverse("questions:tag", args=["unknown"])):
            response = self.client.get(path)
            self.assertEqual(response.context["page_obj"].paginator.count, 0)
            self.assertContains(response, "Вопросов пока нет")
            self.assertNotContains(response, 'aria-label="Страницы"')

    def test_question_answers_are_paginated_on_server(self):
        path = reverse("questions:question", args=[1])
        first = self.client.get(path)
        second = self.client.get(path, {"page": 2})
        self.assertEqual(first.context["page_obj"].paginator.count, len(ANSWERS))
        self.assertEqual([item["id"] for item in first.context["page_obj"]], list(range(1, 11)))
        self.assertEqual([item["id"] for item in second.context["page_obj"]], list(range(11, 21)))
        self.assertContains(first, 'aria-pressed="true"')

    def test_question_without_answers(self):
        response = self.client.get(reverse("questions:question", args=[35]))
        self.assertContains(response, "Ответов пока нет")
        self.assertEqual(response.context["question"]["id"], 35)

    def test_missing_question_is_404(self):
        for question_id in (0, 99999):
            self.assertEqual(self.client.get(reverse("questions:question", args=[question_id])).status_code, 404)

    def test_invalid_page_on_all_paginated_routes(self):
        paths = (reverse("questions:index"), reverse("questions:hot"), reverse("questions:tag", args=["rag"]), reverse("questions:question", args=[1]))
        for path in paths:
            for value in ("wrong", "0", "-1", "99999"):
                with self.subTest(path=path, value=value):
                    response = self.client.get(path, {"page": value})
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.context["page_obj"].number, 1)

    def test_query_is_escaped_in_rendered_html(self):
        response = self.client.get(reverse("questions:index"), {"q": '<script>alert("x")</script>'})
        self.assertNotContains(response, '<script>alert("x")</script>')
        self.assertContains(response, "&lt;script&gt;")
