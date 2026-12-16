from questions.models import Tag
from .models import Profile


def community(request):
    return {
        'popular_tags': Tag.objects.popular()[:20],
        'best_members': Profile.objects.best()[:4],
    }
