"""Сериализуемые снимки правой колонки, общие для HTTP и Celery."""
from datetime import timedelta
from dateutil.relativedelta import relativedelta
from django.core.cache import cache
from django.db.models import Count, Exists, IntegerField, OuterRef, Subquery, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone
from questions.models import Answer, Question, Tag
from .models import Profile

POPULAR_TAGS_KEY = 'sidebar:popular-tags:v1'
BEST_MEMBERS_KEY = 'sidebar:best-members:v1'


def load_popular_tags():
    since = timezone.now() - relativedelta(months=3)
    tags = Tag.objects.filter(questions__created_at__gte=since).annotate(
        question_count=Count('questions')).order_by('-question_count', 'name')[:10]
    return [{'name': tag.name, 'url': tag.get_absolute_url()} for tag in tags]


def load_best_members():
    since = timezone.now() - timedelta(days=7)

    def recent(model):
        return model.objects.filter(author_id=OuterRef('user_id'), created_at__gte=since)

    def scores(model):
        return recent(model).order_by().values(
            'author_id').annotate(score=Sum('rating')).values('score')[:1]
    members = Profile.objects.select_related('user').annotate(
        weekly_score=Coalesce(Subquery(scores(Question)), Value(0), output_field=IntegerField()) +
                     Coalesce(Subquery(scores(Answer)), Value(0), output_field=IntegerField()),
    ).filter(Exists(recent(Question)) | Exists(recent(Answer))).order_by('-weekly_score', 'pk')[:10]
    return [{'display_name': m.display_name, 'avatar_url': m.avatar_url,
             'reputation': m.weekly_score} for m in members]


def cached(key, loader):
    result = cache.get(key)
    if result is None:
        result = loader()
        cache.set(key, result, timeout=600)
    return result
