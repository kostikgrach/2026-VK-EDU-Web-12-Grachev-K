import re

from django.conf import settings
from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import SearchQuery, SearchRank, SearchVector, SearchVectorField
from django.core.exceptions import ObjectDoesNotExist
from django.db import models
from django.db.models import Count, OuterRef, Q, Subquery, Value
from django.db.models.functions import Coalesce
from django.templatetags.static import static
from django.urls import reverse
from django.utils import timezone


class TagQuerySet(models.QuerySet):
    def popular(self):
        return self.annotate(question_count=Count('questions')).order_by('-question_count', 'name')


class Tag(models.Model):
    name = models.SlugField('название', max_length=64, unique=True, allow_unicode=True)
    objects = TagQuerySet.as_manager()

    class Meta:
        verbose_name = 'тег'
        verbose_name_plural = 'теги'
        ordering = ['name']

    def get_absolute_url(self):
        return reverse('questions:tag', args=[self.name])

    def __str__(self):
        return self.name


class QuestionQuerySet(models.QuerySet):
    def for_display(self):
        counts = Answer.objects.filter(question_id=OuterRef('pk')).order_by().values(
            'question_id').annotate(total=Count('pk')).values('total')
        return self.select_related('author__profile').prefetch_related('tags').annotate(
            answer_count=Coalesce(Subquery(counts[:1]), Value(0)))

    def with_vote(self, user):
        if not user.is_authenticated:
            return self.annotate(user_vote=Value(0))
        votes = QuestionLike.objects.filter(question_id=OuterRef('pk'), user_id=user.pk).values('value')
        return self.annotate(user_vote=Coalesce(Subquery(votes[:1]), Value(0)))

    def new(self):
        return self.for_display().order_by('-created_at', '-pk')

    def best(self):
        return self.for_display().order_by('-rating', '-created_at', '-pk')

    def by_tag(self, tag):
        return self.best().filter(tags=tag)

    def search(self, query):
        query = (query or '').strip()[:150]
        if not query:
            return self
        words = re.findall(r'\w+', query, flags=re.UNICODE)[:10]
        if not words:
            return self.none()
        search = SearchQuery(' & '.join(word + ':*' for word in words), search_type='raw', config='russian')
        return self.filter(search_document=search).annotate(
            search_rank=SearchRank('search_document', search)).order_by('-search_rank', '-pk')


class AuthoredModel(models.Model):
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                               verbose_name='автор')
    text = models.TextField('текст')
    created_at = models.DateTimeField('дата создания', default=timezone.now, db_index=True)
    rating = models.IntegerField('рейтинг', default=0, db_index=True)

    class Meta:
        abstract = True

    @property
    def author_name(self):
        return self.author.get_full_name() or self.author.username

    @property
    def avatar_url(self):
        try:
            return self.author.profile.avatar_url
        except ObjectDoesNotExist:
            return static('core/img/avatar-0.svg')


class Question(AuthoredModel):
    search_document = models.GeneratedField(
        expression=SearchVector('title', 'text', config='russian'),
        output_field=SearchVectorField(), db_persist=True)
    title = models.CharField('заголовок', max_length=150)
    tags = models.ManyToManyField(Tag, related_name='questions', verbose_name='теги', blank=True)
    objects = QuestionQuerySet.as_manager()

    class Meta:
        verbose_name = 'вопрос'
        verbose_name_plural = 'вопросы'
        ordering = ['-created_at', '-pk']
        indexes = [models.Index(fields=['-rating', '-created_at', '-id'], name='question_best_idx'),
                   GinIndex(fields=['search_document'], name='question_search_gin')]

    def get_absolute_url(self):
        return reverse('questions:question', args=[self.pk])

    def __str__(self):
        return self.title


class AnswerQuerySet(models.QuerySet):
    def with_vote(self, user):
        if not user.is_authenticated:
            return self.annotate(user_vote=Value(0))
        votes = AnswerLike.objects.filter(answer_id=OuterRef('pk'), user_id=user.pk).values('value')
        return self.annotate(user_vote=Coalesce(Subquery(votes[:1]), Value(0)))

    def page_number(self, answer, per_page=10):
        before = self.filter(question_id=answer.question_id).filter(
            Q(rating__gt=answer.rating)
            | Q(rating=answer.rating, created_at__lt=answer.created_at)
            | Q(rating=answer.rating, created_at=answer.created_at, pk__lt=answer.pk)
        ).count()
        return before // per_page + 1

    def for_question(self, question):
        return self.filter(question=question).select_related('author__profile').order_by(
            '-rating', 'created_at', 'pk')


class Answer(AuthoredModel):
    question = models.ForeignKey(Question, related_name='answers', on_delete=models.CASCADE,
                                 verbose_name='вопрос')
    accepted = models.BooleanField('принятый ответ', default=False)
    objects = AnswerQuerySet.as_manager()

    class Meta:
        verbose_name = 'ответ'
        verbose_name_plural = 'ответы'
        ordering = ['-rating', 'created_at', 'pk']
        indexes = [models.Index(fields=['question', '-rating', 'created_at'], name='answer_question_order_idx')]
        constraints = [models.UniqueConstraint(fields=['question'], condition=Q(accepted=True),
                                                name='one_accepted_answer_per_question')]

    def get_absolute_url(self):
        page = Answer.objects.page_number(self)
        return f'{self.question.get_absolute_url()}?page={page}#answer-{self.pk}'

    def __str__(self):
        return f'Ответ №{self.pk} на вопрос №{self.question_id}'


class Vote(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                             verbose_name='пользователь')
    value = models.SmallIntegerField('оценка', choices=[(1, 'Нравится'), (-1, 'Не нравится')])
    created_at = models.DateTimeField('дата оценки', default=timezone.now)

    class Meta:
        abstract = True

    def __str__(self):
        return f'Оценка {self.value:+d} от пользователя №{self.user_id}'


class QuestionLike(Vote):
    question = models.ForeignKey(Question, related_name='likes', on_delete=models.CASCADE,
                                 verbose_name='вопрос')

    class Meta:
        verbose_name = 'оценка вопроса'
        verbose_name_plural = 'оценки вопросов'
        unique_together = [('user', 'question')]
        constraints = [models.CheckConstraint(condition=Q(value__in=[-1, 1]), name='question_vote_value')]


class AnswerLike(Vote):
    answer = models.ForeignKey(Answer, related_name='likes', on_delete=models.CASCADE,
                               verbose_name='ответ')

    class Meta:
        verbose_name = 'оценка ответа'
        verbose_name_plural = 'оценки ответов'
        unique_together = [('user', 'answer')]
        constraints = [models.CheckConstraint(condition=Q(value__in=[-1, 1]), name='answer_vote_value')]
