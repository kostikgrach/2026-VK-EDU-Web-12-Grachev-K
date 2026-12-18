from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.utils import timezone

from core.models import Profile
from .models import Answer, AnswerLike, Question, QuestionLike, Tag

User = get_user_model()


class PostingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.author = User.objects.create_user('author')
        cls.other = User.objects.create_user('other')
        Profile.objects.create(user=cls.author)
        Profile.objects.create(user=cls.other)
        cls.question = Question.objects.create(author=cls.author, title='Как улучшить поиск RAG?', text='Подробности вопроса')

    def test_ask_requires_login_for_get_and_post(self):
        for method in ('get', 'post'):
            response = getattr(self.client, method)('/ask/')
            self.assertRedirects(response, '/login/?next=/ask/')

    def test_valid_question_saves_author_and_normalized_tags(self):
        self.client.force_login(self.author)
        response = self.client.post('/ask/', {'title': 'Как настроить поиск RAG?', 'text': 'Описание задачи достаточно подробное.',
                                    'tags': ' RAG, python, rag ', 'author': self.other.pk})
        question = Question.objects.exclude(pk=self.question.pk).get()
        self.assertRedirects(response, question.get_absolute_url())
        self.assertEqual(question.author, self.author)
        self.assertEqual(set(question.tags.values_list('name', flat=True)), {'rag', 'python'})

    def test_invalid_tags_and_fields_keep_input_and_do_not_create_question(self):
        self.client.force_login(self.author)
        for tags in ('one,two,three,four', 'bad/tag', 'with space', ',,,'):
            response = self.client.post('/ask/', {'title': 'Сохранённый заголовок', 'text': 'Достаточно подробный текст вопроса.', 'tags': tags})
            self.assertIn('tags', response.context['form'].errors)
            self.assertEqual(response.context['form']['tags'].value(), tags)
            self.assertEqual(response.context['form']['title'].value(), 'Сохранённый заголовок')
            self.assertEqual(Question.objects.count(), 1)
        self.assertFalse(Tag.objects.exists())

    def test_answer_redirects_to_its_page_and_anchor(self):
        self.client.force_login(self.other)
        old_time = timezone.now() - timedelta(days=1)
        Answer.objects.bulk_create([Answer(question=self.question, author=self.author, text=f'Ответ {i}', created_at=old_time) for i in range(22)])
        response = self.client.post(self.question.get_absolute_url(), {'text': 'Новый подробный ответ для автора вопроса.'})
        answer = Answer.objects.order_by('-pk').first()
        self.assertEqual(answer.author, self.other)
        self.assertEqual(response.url, f'{self.question.get_absolute_url()}?page=3#answer-{answer.pk}')
        self.assertContains(self.client.get(response.url), f'id="answer-{answer.pk}"')

    def test_anonymous_or_invalid_answer_is_not_saved(self):
        self.assertRedirects(self.client.post(self.question.get_absolute_url(), {'text': 'Подробный, но анонимный ответ.'}),
                             f'/login/?next={self.question.get_absolute_url()}')
        self.client.force_login(self.other)
        response = self.client.post(self.question.get_absolute_url(), {'text': 'Коротко'})
        self.assertEqual(response.context['form']['text'].value(), 'Коротко')
        self.assertIn('text', response.context['form'].errors)
        self.assertEqual(Answer.objects.count(), 0)

    def test_guest_controls_explain_login_requirement(self):
        response = self.client.get(self.question.get_absolute_url())
        self.assertContains(response, 'title="Войдите, чтобы оценить публикацию"')
        self.assertContains(response, 'title="Войдите, чтобы написать ответ"')
        self.assertNotContains(response, 'data-accept')

    def test_writes_require_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.author)
        self.assertEqual(client.post('/ask/', {}).status_code, 403)
        self.assertEqual(client.post(self.question.get_absolute_url(), {}).status_code, 403)


class AjaxTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.author = User.objects.create_user('author')
        cls.other = User.objects.create_user('other')
        Profile.objects.create(user=cls.author)
        Profile.objects.create(user=cls.other)
        cls.question = Question.objects.create(author=cls.author, title='Вопрос', text='Текст')
        cls.answer = Answer.objects.create(question=cls.question, author=cls.other, text='Ответ')
        cls.second = Answer.objects.create(question=cls.question, author=cls.other, text='Другой ответ')
        cls.other_question = Question.objects.create(author=cls.other, title='Другой', text='Текст')
        cls.foreign_answer = Answer.objects.create(question=cls.other_question, author=cls.other, text='Чужой ответ')

    def test_authentication_and_method_errors_are_json(self):
        for path in ('/api/questions/vote/', '/api/answers/vote/', '/api/answers/accept/'):
            response = self.client.post(path, {})
            self.assertEqual(response.status_code, 401)
            self.assertIn('error', response.json())
            response = self.client.get(path)
            self.assertEqual(response.status_code, 405)
            self.assertIn('error', response.json())

    def test_question_vote_toggle_switch_and_persistence(self):
        self.client.force_login(self.other)
        for value, expected_rating, expected_vote in ((1, 1, 1), (1, 0, 0), (-1, -1, -1), (1, 1, 1)):
            response = self.client.post('/api/questions/vote/', {'id': self.question.pk, 'value': value})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()['rating'], expected_rating)
            self.assertEqual(response.json()['vote'], expected_vote)
        self.assertEqual(QuestionLike.objects.count(), 1)
        self.question.refresh_from_db()
        self.author.profile.refresh_from_db()
        self.assertEqual(self.question.rating, 1)
        self.assertEqual(self.author.profile.reputation, 1)
        response = self.client.get(self.question.get_absolute_url())
        self.assertEqual(response.context['question'].user_vote, 1)

    def test_answer_vote_updates_rating_and_reputation(self):
        self.client.force_login(self.author)
        response = self.client.post('/api/answers/vote/', {'id': self.answer.pk, 'value': -1})
        self.assertEqual(response.json()['rating'], -1)
        self.assertEqual(AnswerLike.objects.count(), 1)
        self.other.profile.refresh_from_db()
        self.assertEqual(self.other.profile.reputation, -1)

    def test_bad_parameters_are_json_and_do_not_change_data(self):
        self.client.force_login(self.other)
        for path, pk in (('/api/questions/vote/', self.question.pk), ('/api/answers/vote/', self.answer.pk)):
            for payload in ({}, {'id': pk, 'value': 9}, {'id': 'invalid', 'value': 1}, {'id': 99999999, 'value': 1}):
                response = self.client.post(path, payload)
                self.assertEqual(response.status_code, 400)
                self.assertIn('errors', response.json())
        self.assertEqual(QuestionLike.objects.count(), 0)
        self.assertEqual(AnswerLike.objects.count(), 0)

    def test_only_question_author_can_accept_and_answer_must_belong_to_question(self):
        self.client.force_login(self.other)
        payload = {'question': self.question.pk, 'answer': self.answer.pk}
        self.assertEqual(self.client.post('/api/answers/accept/', payload).status_code, 403)
        self.client.force_login(self.author)
        response = self.client.post('/api/answers/accept/', {'question': self.question.pk, 'answer': self.foreign_answer.pk})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Answer.objects.filter(accepted=True).exists())

    def test_accept_switch_and_clear_returns_updated_state(self):
        self.client.force_login(self.author)
        for answer, expected in ((self.answer, self.answer.pk), (self.second, self.second.pk), (self.second, None)):
            response = self.client.post('/api/answers/accept/', {'question': self.question.pk, 'answer': answer.pk})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()['accepted_answer_id'], expected)
            self.assertEqual(list(Answer.objects.filter(accepted=True).values_list('pk', flat=True)), [] if expected is None else [expected])

    def test_ajax_csrf_failures_are_json_and_valid_token_is_accepted(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.author)
        payload = {'id': self.question.pk, 'value': 1}
        response = client.post('/api/questions/vote/', payload)
        self.assertEqual(response.status_code, 403)
        self.assertIn('CSRF', response.json()['error'])
        client.get('/')
        token = client.cookies['csrftoken'].value
        self.assertEqual(client.post('/api/questions/vote/', payload, HTTP_X_CSRFTOKEN=token).status_code, 200)
        self.assertEqual(client.post('/api/answers/accept/', {'question': self.question.pk, 'answer': self.answer.pk}).status_code, 403)
