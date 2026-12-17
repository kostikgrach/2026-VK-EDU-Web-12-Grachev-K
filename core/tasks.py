from celery import shared_task
from django.core.cache import cache
from .sidebar import BEST_MEMBERS_KEY, POPULAR_TAGS_KEY, load_best_members, load_popular_tags


@shared_task
def refresh_popular_tags():
    data = load_popular_tags()
    cache.set(POPULAR_TAGS_KEY, data, timeout=600)
    return len(data)


@shared_task
def refresh_best_members():
    data = load_best_members()
    cache.set(BEST_MEMBERS_KEY, data, timeout=600)
    return len(data)
