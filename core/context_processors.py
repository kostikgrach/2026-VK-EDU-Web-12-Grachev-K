from .sidebar import BEST_MEMBERS_KEY, POPULAR_TAGS_KEY, cached, load_best_members, load_popular_tags


def community(request):
    return {'popular_tags': cached(POPULAR_TAGS_KEY, load_popular_tags),
            'best_members': cached(BEST_MEMBERS_KEY, load_best_members)}
