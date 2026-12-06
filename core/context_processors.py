from collections import Counter
from questions.data import QUESTIONS


def community(request):
    counts = Counter(tag for question in QUESTIONS for tag in question["tags"])
    return {
        "popular_tags": [tag for tag, _ in counts.most_common(20)],
        "best_members": [
            {"name": "Алексей Морозов", "score": "1 280", "avatar": "core/img/avatar-0.svg"},
            {"name": "Мария Белова", "score": "960", "avatar": "core/img/avatar-1.svg"},
            {"name": "Денис Волков", "score": "845", "avatar": "core/img/avatar-2.svg"},
            {"name": "Анна Ким", "score": "720", "avatar": "core/img/avatar-3.svg"},
        ],
    }
