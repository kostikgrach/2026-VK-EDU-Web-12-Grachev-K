from datetime import timedelta
from unittest.mock import patch

import jwt
from dateutil.relativedelta import relativedelta
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.db import connection, transaction
from django.test import TestCase, override_settings
from django.utils import timezone

from core.context_processors import community
from core.models import Profile
from core.sidebar import load_best_members, load_popular_tags
from core.tasks import refresh_best_members, refresh_popular_tags
from .forms import AnswerForm
from .models import Answer, Question, Tag
from .tasks import email_new_answer, publish_new_answer

User = get_user_model()


class ExtraFeaturesTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user('extra', email='owner@example.test')
        Profile.objects.create(user=self.user)
        self.question = Question.objects.create(author=self.user, title='Эмбеддинги для поиска документов',
                                               text='Практическое применение нейросетей в медицине')

    def tearDown(self):
        cache.clear()

    def test_tag_window_limit_and_cache_fallback(self):
        for n in range(12):
            self.question.tags.add(Tag.objects.create(name=f'tag-{n:02}'))
        old = Question.objects.create(author=self.user, title='Старый вопрос', text='text',
                                      created_at=timezone.now() - relativedelta(months=3, days=1))
        old.tags.add(Tag.objects.create(name='old'))
        data = load_popular_tags()
        self.assertEqual(len(data), 10)
        self.assertNotIn('old', [tag['name'] for tag in data])
        community(None)
        with self.assertNumQueries(0):
            self.assertEqual(community(None)['popular_tags'], data)
        self.assertEqual(refresh_popular_tags(), 10)
        self.assertEqual(refresh_best_members(), 1)

    def test_members_use_weekly_question_and_answer_ratings(self):
        other = User.objects.create_user('other')
        Profile.objects.create(user=other, reputation=10000)
        Question.objects.filter(pk=self.question.pk).update(rating=3)
        Answer.objects.create(author=self.user, question=self.question, text='text', rating=5)
        Answer.objects.create(author=other, question=self.question, text='old', rating=999,
                              created_at=timezone.now() - timedelta(days=8))
        Answer.objects.create(author=other, question=self.question, text='new', rating=1)
        members = load_best_members()
        self.assertEqual([(m['display_name'], m['reputation']) for m in members], [('extra', 8), ('other', 1)])

    def test_indexed_search_title_body_prefix_morphology_and_update(self):
        for query in ['эмбеддинг', 'документ', 'медицин', 'нейросеть', 'поис']:
            with self.subTest(query=query):
                self.assertEqual(list(Question.objects.search(query)), [self.question])
        Question.objects.filter(pk=self.question.pk).update(text='Квантовый вычислитель')
        self.assertEqual(Question.objects.search('квантов').count(), 1)
        self.assertEqual(Question.objects.search('медицин').count(), 0)
        self.assertEqual(Question.objects.search("' & | :*").count(), 0)
        with connection.cursor() as cursor:
            cursor.execute("SELECT indexdef FROM pg_indexes WHERE indexname = 'question_search_gin'")
            self.assertIn('USING gin', cursor.fetchone()[0])

    def test_search_suggestions_and_minimum_length(self):
        self.assertEqual(self.client.get('/api/search/', {'q': 'медицин'}).json()['results'][0]['url'],
                         self.question.get_absolute_url())
        self.assertEqual(self.client.get('/api/search/', {'q': 'м'}).json(), {'results': []})

    @override_settings(CENTRIFUGO_TOKEN_SECRET='secret-with-at-least-32-characters-long')
    def test_connection_token_guest_user_and_expiry(self):
        response = self.client.get('/api/realtime/token/')
        token = response.json()['token']
        payload = jwt.decode(token, 'secret-with-at-least-32-characters-long', algorithms=['HS256'])
        self.assertEqual(payload['sub'], 'guest')
        self.assertGreater(payload['exp'], timezone.now().timestamp())
        self.assertEqual(response['Cache-Control'], 'no-store')
        self.client.force_login(self.user)
        payload = jwt.decode(self.client.get('/api/realtime/token/').json()['token'],
                             'secret-with-at-least-32-characters-long', algorithms=['HS256'])
        self.assertEqual(payload['sub'], str(self.user.pk))

    def test_notifications_only_after_commit(self):
        form = AnswerForm({'text': 'Достаточно подробный ответ на вопрос'}, user=self.user, question=self.question)
        self.assertTrue(form.is_valid())
        with patch('questions.notifications.publish_new_answer.delay') as publish, patch('questions.notifications.email_new_answer.delay') as email:
            with self.captureOnCommitCallbacks(execute=True):
                answer = form.save()
                publish.assert_not_called()
                email.assert_not_called()
            publish.assert_called_once_with(answer.pk)
            email.assert_called_once_with(answer.pk)

    def test_rolled_back_answer_does_not_queue_notifications(self):
        with patch('questions.notifications.notify_answer') as notify:
            with self.captureOnCommitCallbacks(execute=True):
                try:
                    with transaction.atomic():
                        form = AnswerForm({'text': 'Этот ответ будет отменён транзакцией'},
                                          user=self.user, question=self.question)
                        self.assertTrue(form.is_valid())
                        form.save()
                        raise ValueError('rollback')
                except ValueError:
                    pass
            notify.assert_not_called()
        self.assertFalse(Answer.objects.exists())

    @override_settings(SITE_URL='http://localhost:8001')
    def test_email_recipient_content_and_missing_answer(self):
        answer = Answer.objects.create(author=self.user, question=self.question, text='Проверочный ответ')
        email_new_answer(answer.pk)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['owner@example.test'])
        self.assertIn('http://localhost:8001' + answer.get_absolute_url(), mail.outbox[0].body)
        email_new_answer(999999)
        self.assertEqual(len(mail.outbox), 1)

    @override_settings(CENTRIFUGO_API_KEY='key', CENTRIFUGO_API_URL='http://centrifugo:8000/api/publish')
    @patch('questions.tasks.requests.post')
    def test_publication_channel_payload(self, post):
        answer = Answer.objects.create(author=self.user, question=self.question, text='text')
        post.return_value.json.return_value = {'result': {}}
        publish_new_answer(answer.pk)
        self.assertEqual(post.call_args.kwargs['json'], {'channel': f'questions:{self.question.pk}',
                         'data': {'answer_id': answer.pk, 'question_id': self.question.pk}})
        self.assertEqual(post.call_args.kwargs['headers'], {'X-API-Key': 'key'})

    def test_fragment_escapes_text_and_respects_current_user_permissions(self):
        answer = Answer.objects.create(author=self.user, question=self.question, text='<script>alert(1)</script>')
        url = f'/api/questions/{self.question.pk}/answers/{answer.pk}/'
        response = self.client.get(url).json()
        self.assertIn('&lt;script&gt;', response['html'])
        self.assertNotIn('data-accept', response['html'])
        self.client.force_login(self.user)
        self.assertIn('data-accept', self.client.get(url).json()['html'])
        other = Question.objects.create(author=self.user, title='Другой вопрос', text='text')
        self.assertEqual(self.client.get(f'/api/questions/{other.pk}/answers/{answer.pk}/').status_code, 404)
