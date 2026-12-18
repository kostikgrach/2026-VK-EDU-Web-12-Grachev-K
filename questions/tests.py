from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, connection, transaction
from django.db.models import Sum
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from core.models import Profile
from core.utils import paginate
from .models import Answer, AnswerLike, Question, QuestionLike, Tag

User = get_user_model()


class ModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='author')
        self.profile = Profile.objects.create(user=self.user)
        self.question = Question.objects.create(author=self.user, title='Вопрос о RAG', text='Текст вопроса')
        self.answer = Answer.objects.create(author=self.user, question=self.question, text='Ответ')

    def test_profile_one_to_one(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Profile.objects.create(user=self.user)

    def test_duplicate_votes_rejected_in_database(self):
        for model, field, entity in ((QuestionLike, 'question', self.question), (AnswerLike, 'answer', self.answer)):
            with self.subTest(model=model.__name__):
                model.objects.create(user=self.user, value=1, **{field: entity})
                with self.assertRaises(IntegrityError), transaction.atomic():
                    model.objects.create(user=self.user, value=-1, **{field: entity})

    def test_invalid_vote_value_rejected(self):
        for model, field, entity in ((QuestionLike, 'question', self.question), (AnswerLike, 'answer', self.answer)):
            with self.subTest(model=model.__name__):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    model.objects.create(user=self.user, value=0, **{field: entity})

    def test_only_one_accepted_answer_per_question(self):
        self.answer.accepted = True
        self.answer.save()
        with self.assertRaises(IntegrityError), transaction.atomic():
            Answer.objects.create(author=self.user, question=self.question, text='Другой', accepted=True)

    def test_rating_and_reputation_follow_vote_changes(self):
        for model, field, entity in ((QuestionLike, 'question', self.question), (AnswerLike, 'answer', self.answer)):
            vote = model.objects.create(user=self.user, value=1, **{field: entity})
            entity.refresh_from_db()
            self.profile.refresh_from_db()
            self.assertEqual(entity.rating, 1)
            self.assertEqual(self.profile.reputation, 1)
            vote.value = -1
            vote.save()
            entity.refresh_from_db()
            self.assertEqual(entity.rating, -1)
            vote.delete()
            entity.refresh_from_db()
            self.profile.refresh_from_db()
            self.assertEqual(entity.rating, 0)
            self.assertEqual(self.profile.reputation, 0)

    def test_avatar_fallback_without_profile(self):
        self.profile.delete()
        fresh = Question.objects.select_related('author__profile').get(pk=self.question.pk)
        self.assertEqual(fresh.avatar_url, '/static/core/img/avatar-0.svg')


class ForumViewsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username='author')
        Profile.objects.create(user=cls.user)
        cls.tag = Tag.objects.create(name='rag')
        cls.other_tag = Tag.objects.create(name='промпты')
        now = timezone.now()
        cls.items = Question.objects.bulk_create([
            Question(author=cls.user, title=f'Как применить RAG {i}?', text=f'Практическая задача {i}',
                     rating=i % 7, created_at=now + timedelta(seconds=i)) for i in range(25)
        ])
        Question.tags.through.objects.bulk_create([
            Question.tags.through(question_id=q.pk, tag_id=cls.tag.pk) for q in cls.items
        ])
        cls.question = cls.items[0]
        cls.answers = Answer.objects.bulk_create([
            Answer(question=cls.question, author=cls.user, text=f'Полезный ответ {i}', rating=30-i,
                   accepted=i == 0) for i in range(23)
        ])

    def test_all_routes_render_correct_templates(self):
        pages = [('questions:index', [], 'questions/index.html'),
                 ('questions:hot', [], 'questions/hot.html'),
                 ('questions:tag', ['rag'], 'questions/tag.html'),
                 ('questions:question', [self.question.pk], 'questions/question.html'),
                 ('questions:ask', [], 'questions/ask.html'),
                 ('core:login', [], 'core/login.html'), ('core:signup', [], 'core/signup.html'),
                 ('core:profile', [], 'core/profile.html')]
        for name, args, template in pages:
            with self.subTest(name=name):
                if name in ('questions:ask', 'core:profile'):
                    self.client.force_login(self.user)
                elif name in ('core:login', 'core:signup'):
                    self.client.logout()
                response = self.client.get(reverse(name, args=args))
                self.assertEqual(response.status_code, 200)
                self.assertTemplateUsed(response, template)
                self.assertTemplateUsed(response, 'base.html')

    def test_new_and_hot_manager_ordering(self):
        self.assertEqual(list(Question.objects.new().values_list('pk', flat=True)), [q.pk for q in reversed(self.items)])
        expected = sorted(self.items, key=lambda q: (q.rating, q.created_at, q.pk), reverse=True)
        response = self.client.get(reverse('questions:hot'))
        self.assertEqual([q.pk for q in response.context['page_obj']], [q.pk for q in expected[:10]])

    def test_tag_filters_and_existing_empty_tag(self):
        response = self.client.get(reverse('questions:tag', args=['rag']))
        self.assertEqual(response.context['page_obj'].paginator.count, 25)
        empty = self.client.get(reverse('questions:tag', args=['промпты']))
        self.assertContains(empty, 'Вопросов пока нет')

    def test_missing_objects_and_malformed_ids_are_404(self):
        for path in ('/question/9999999/', '/question/0/', '/question/-1/', '/question/nope/', '/tag/unknown/'):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 404)

    def test_pagination_for_questions_answers_and_bad_numbers(self):
        for path in ('/', '/hot/', '/tag/rag/', self.question.get_absolute_url()):
            first = self.client.get(path).context['page_obj']
            second = self.client.get(path, {'page': 2}).context['page_obj']
            self.assertFalse({x.pk for x in first} & {x.pk for x in second})
            for value in ('0', '-1', 'abc', '999999'):
                self.assertEqual(self.client.get(path, {'page': value}).context['page_obj'].number, 1)

    def test_search_keeps_query_and_escapes_html(self):
        response = self.client.get('/', {'q': 'RAG'})
        self.assertContains(response, '?page=2&amp;q=RAG')
        escaped = self.client.get('/', {'q': '<script>alert(1)</script>'})
        self.assertNotContains(escaped, '<script>alert(1)</script>')
        self.assertContains(escaped, '&lt;script&gt;')

    def test_answers_and_counts_from_database(self):
        response = self.client.get(self.question.get_absolute_url())
        self.assertEqual(response.context['question'].answer_count, 23)
        self.assertEqual(response.context['page_obj'].paginator.count, 23)
        self.assertContains(response, 'Полезный ответ')
        self.assertContains(response, 'Ответ принят')

    def test_no_answers_state(self):
        self.assertContains(self.client.get(self.items[-1].get_absolute_url()), 'Ответов пока нет')

    def test_list_and_answer_query_counts_do_not_grow_with_page_size(self):
        for path in ('/', '/hot/', '/tag/rag/', self.question.get_absolute_url()):
            self.client.get(path)  # Прогреть общий кеш правой колонки.
            counts = []
            for size in (1, 10):
                with patch('questions.views.paginate', side_effect=lambda qs, request: paginate(qs, request, per_page=size)):
                    with CaptureQueriesContext(connection) as captured:
                        response = self.client.get(path)
                        self.assertEqual(response.status_code, 200)
                    counts.append(len(captured))
            self.assertEqual(counts[0], counts[1], (path, counts))


class EmptyDatabaseTests(TestCase):
    def test_empty_database_pages(self):
        for path in ('/', '/hot/'):
            self.assertContains(self.client.get(path), 'Вопросов пока нет')
        self.assertEqual(self.client.get('/tag/rag/').status_code, 404)
        self.assertEqual(self.client.get('/question/1/').status_code, 404)


class FillDatabaseTests(TestCase):
    def test_exact_counts_repeatability_and_cached_ratings(self):
        for _ in range(2):
            call_command('fill_db', 2, stdout=StringIO())
        self.assertEqual(User.objects.count(), 4)
        self.assertEqual(Profile.objects.count(), 4)
        self.assertEqual(Tag.objects.count(), 4)
        self.assertEqual(Question.objects.count(), 40)
        self.assertEqual(Answer.objects.count(), 400)
        self.assertEqual(QuestionLike.objects.count() + AnswerLike.objects.count(), 800)
        for model in (Question, Answer):
            for item in model.objects.annotate(actual=Sum('likes__value')):
                self.assertEqual(item.rating, item.actual or 0)
        actual = sum(QuestionLike.objects.values_list('value', flat=True)) + sum(AnswerLike.objects.values_list('value', flat=True))
        self.assertEqual(sum(Profile.objects.values_list('reputation', flat=True)), actual)

    def test_generation_batches_queries_instead_of_saving_each_row(self):
        counts = []
        for ratio in (2, 3):
            with CaptureQueriesContext(connection) as captured:
                call_command('fill_db', ratio, stdout=StringIO())
            counts.append(len(captured))
        self.assertEqual(counts[0], counts[1])
        self.assertLess(counts[0], 30)

    @override_settings(DEBUG=True)
    def test_large_inserts_are_not_retained_in_debug_query_log(self):
        connection.queries_log.clear()
        output = StringIO()
        call_command('fill_db', 2, stdout=output)
        self.assertFalse(any('INSERT INTO' in item['sql'] for item in connection.queries))
        self.assertIn('Ответы:', output.getvalue())
        self.assertIn('Фиксация транзакции', output.getvalue())

    def test_invalid_ratio_does_not_add_data(self):
        for ratio in (0, -1, 1):
            with self.assertRaises(CommandError):
                call_command('fill_db', ratio, stdout=StringIO())
        self.assertEqual(User.objects.count(), 0)


class AdminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser('testadmin', 'testadmin@example.com', 'test-password')
        Profile.objects.create(user=cls.admin)
        cls.tag = Tag.objects.create(name='rag')
        cls.question = Question.objects.create(author=cls.admin, title='Админка', text='Вопрос')
        cls.answer = Answer.objects.create(author=cls.admin, question=cls.question, text='Ответ')
        cls.q_vote = QuestionLike.objects.create(user=cls.admin, question=cls.question, value=1)
        cls.a_vote = AnswerLike.objects.create(user=cls.admin, answer=cls.answer, value=1)

    def setUp(self):
        self.client.force_login(self.admin)

    def test_models_registered_and_admin_forms_render(self):
        models = [('core', 'profile', self.admin.profile.pk), ('questions', 'tag', self.tag.pk),
                  ('questions', 'question', self.question.pk), ('questions', 'answer', self.answer.pk),
                  ('questions', 'questionlike', self.q_vote.pk), ('questions', 'answerlike', self.a_vote.pk)]
        for app, name, pk in models:
            for suffix, args in (('changelist', []), ('add', []), ('change', [pk])):
                with self.subTest(model=name, page=suffix):
                    self.assertEqual(self.client.get(reverse(f'admin:{app}_{name}_{suffix}', args=args)).status_code, 200)

    def test_user_profile_inline_and_question_answer_inline(self):
        self.assertContains(self.client.get(reverse('admin:auth_user_change', args=[self.admin.pk])), 'profile-0')
        self.assertContains(self.client.get(reverse('admin:questions_question_change', args=[self.question.pk])), 'answers-0')

    def test_question_inline_does_not_make_one_query_per_answer(self):
        url = reverse('admin:questions_question_change', args=[self.question.pk])
        self.client.get(url)  # Warm content-type and permission caches.
        with CaptureQueriesContext(connection) as first:
            self.client.get(url)
        Answer.objects.bulk_create([Answer(question=self.question, author=self.admin, text=f'Ответ {i}') for i in range(9)])
        with CaptureQueriesContext(connection) as second:
            self.client.get(url)
        self.assertEqual(len(first), len(second))

    def test_admin_can_create_and_edit_tag(self):
        self.assertEqual(self.client.post(reverse('admin:questions_tag_add'), {'name': 'агенты'}).status_code, 302)
        tag = Tag.objects.get(name='агенты')
        self.assertEqual(self.client.post(reverse('admin:questions_tag_change', args=[tag.pk]), {'name': 'llm'}).status_code, 302)
        tag.refresh_from_db()
        self.assertEqual(tag.name, 'llm')
