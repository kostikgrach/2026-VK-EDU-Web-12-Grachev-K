from array import array
from datetime import timedelta
from itertools import islice
from time import monotonic
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.test.utils import override_settings
from django.utils import timezone
from faker import Faker

from core.models import Profile
from questions.models import Answer, AnswerLike, Question, QuestionLike, Tag


def batches(iterable, size):
    iterator = iter(iterable)
    while batch := list(islice(iterator, size)):
        yield batch


def insert(model, objects, size, collect_ids=True, progress=None):
    ids = array('q')
    done = 0
    for batch in batches(objects, size):
        created = model.objects.bulk_create(batch, batch_size=size)
        if collect_ids:
            ids.extend(item.pk for item in created)
        done += len(batch)
        if progress:
            progress(done)
    return ids


def update_ratings(model, ids, ratings, size, field='rating', progress=None):
    done = 0
    for batch in batches((model(pk=pk, **{field: rating}) for pk, rating in zip(ids, ratings)), size):
        model.objects.bulk_update(batch, [field], batch_size=size)
        done += len(batch)
        if progress:
            progress(done)


class Progress:
    def __init__(self, stdout, label, total):
        self.stdout, self.label, self.total = stdout, label, total
        self.started = self.last_output = monotonic()
        self.report(0)

    def report(self, done):
        elapsed = monotonic() - self.started
        percent = 100 * done / self.total if self.total else 100
        self.stdout.write(f'{self.label}: {done:,}/{self.total:,} ({percent:.0f}%), {elapsed:.1f} с')
        self.stdout.flush()
        self.last_output = monotonic()

    def __call__(self, done):
        if done == self.total or monotonic() - self.last_output >= 2:
            self.report(done)


class Command(BaseCommand):
    help = 'Добавить ratio пользователей/тегов, 10*ratio вопросов, 100*ratio ответов, 200*ratio оценок.'

    def add_arguments(self, parser):
        parser.add_argument('ratio', nargs='?', type=int, default=100)
        parser.add_argument('--batch-size', type=int, default=1000)
        parser.add_argument('--seed', type=int, default=42)

    @override_settings(DEBUG=False)
    def handle(self, *args, **options):
        # Миллионы SQL-строк в connection.queries могут занять гигабайты при DEBUG=True.
        with transaction.atomic():
            counts = self.fill(options)
            self.stdout.write('Фиксация транзакции: проверка ограничений БД…')
            self.stdout.flush()
        ratio, q_likes, a_likes = counts
        self.stdout.write(self.style.SUCCESS(
            f'Добавлено: пользователей {ratio}, тегов {ratio}, вопросов {10 * ratio}, '
            f'ответов {100 * ratio}, оценок {q_likes + a_likes}.'
        ))

    def progress(self, label, total):
        return Progress(self.stdout, label, total)

    def fill(self, options):
        ratio, size = options['ratio'], options['batch_size']
        if ratio < 2:
            raise CommandError('ratio должен быть >= 2: при ratio=1 для 200 уникальных оценок есть лишь 110 пар пользователь–публикация.')
        if not 1 <= size <= 5000:
            raise CommandError('--batch-size должен быть от 1 до 5000.')
        fake = Faker('ru_RU')
        fake.seed_instance(options['seed'])
        run_id = uuid4().hex[:10]
        now = timezone.now()
        topics = ['llm', 'rag', 'python', 'промпты', 'агенты', 'эмбеддинги', 'нейросети']
        question_texts = [fake.paragraph(nb_sentences=3) for _ in range(256)]
        answer_texts = [fake.paragraph(nb_sentences=2) for _ in range(256)]
        User = get_user_model()
        self.stdout.write(f'Добавление данных: ratio={ratio}, batch_size={size}')
        users = insert(User, (
            User(username=f'ai_{run_id}_{i}', email=f'ai_{run_id}_{i}@example.com',
                 first_name=fake.first_name(), last_name=fake.last_name(), password='!')
            for i in range(ratio)
        ), size, progress=self.progress('Пользователи', ratio))
        profiles = insert(Profile, (Profile(user_id=pk) for pk in users), size,
                          progress=self.progress('Профили', ratio))
        tags = insert(Tag, (Tag(name=f'{topics[i % len(topics)]}-{run_id}-{i}') for i in range(ratio)), size,
                      progress=self.progress('Теги', ratio))
        questions = insert(Question, (
            Question(title=f'Как применять {topics[i % len(topics)]} в проекте? {fake.sentence(nb_words=5)}'[:150],
                     text=question_texts[i % 256], author_id=users[i % ratio],
                     created_at=now - timedelta(seconds=110 * ratio - i))
            for i in range(10 * ratio)
        ), size, progress=self.progress('Вопросы', 10 * ratio))
        Through = Question.tags.through
        insert(Through, (
            Through(question_id=pk, tag_id=tags[(i + offset) % ratio])
            for i, pk in enumerate(questions) for offset in range(min(3, ratio))
        ), size, collect_ids=False, progress=self.progress('Связи вопросов с тегами', 10 * ratio * min(3, ratio)))
        answers = insert(Answer, (
            Answer(question_id=questions[i % len(questions)], author_id=users[(i + 1) % ratio],
                   text=answer_texts[i % 256], accepted=i < len(questions),
                   created_at=now - timedelta(seconds=100 * ratio - i))
            for i in range(100 * ratio)
        ), size, progress=self.progress('Ответы', 100 * ratio))
        q_scores = array('i', [0]) * len(questions)
        a_scores = array('i', [0]) * len(answers)
        reputation = array('i', [0]) * ratio
        # Пары уникальны: каждый проход по сущностям выбирает следующего пользователя.
        q_likes = min(100 * ratio, ratio * len(questions))
        a_likes = 200 * ratio - q_likes

        def votes(model, entity_ids, count, scores, field):
            for i in range(count):
                index = i % len(entity_ids)
                user_index = (i // len(entity_ids) + index) % ratio
                value = -1 if i % 5 == 0 else 1
                scores[index] += value
                author_index = index % ratio if model is QuestionLike else (index + 1) % ratio
                reputation[author_index] += value
                yield model(user_id=users[user_index], value=value, **{field: entity_ids[index]})

        insert(QuestionLike, votes(QuestionLike, questions, q_likes, q_scores, 'question_id'), size, False,
               progress=self.progress('Оценки вопросов', q_likes))
        insert(AnswerLike, votes(AnswerLike, answers, a_likes, a_scores, 'answer_id'), size, False,
               progress=self.progress('Оценки ответов', a_likes))
        update_ratings(Question, questions, q_scores, size, progress=self.progress('Рейтинги вопросов', len(questions)))
        update_ratings(Answer, answers, a_scores, size, progress=self.progress('Рейтинги ответов', len(answers)))
        update_ratings(Profile, profiles, reputation, size, field='reputation',
                       progress=self.progress('Репутация пользователей', len(profiles)))
        return ratio, q_likes, a_likes
