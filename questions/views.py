from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_GET

from core.utils import paginate
from .models import Answer, Question, Tag


def _listing(request, template, queryset, **context):
    query = request.GET.get('q', '').strip()[:150]
    return render(request, template, {
        'page_obj': paginate(queryset.search(query), request),
        'search_query': query, 'pagination_query': query, **context,
    })


@require_GET
def index(request):
    return _listing(request, 'questions/index.html', Question.objects.new(), active_tab='new')


@require_GET
def hot(request):
    return _listing(request, 'questions/hot.html', Question.objects.best(), active_tab='hot')


@require_GET
def tag(request, tag):
    selected_tag = get_object_or_404(Tag, name=tag)
    return _listing(request, 'questions/tag.html', Question.objects.by_tag(selected_tag), selected_tag=selected_tag)


@require_GET
def question(request, question_id):
    item = get_object_or_404(Question.objects.for_display(), pk=question_id)
    return render(request, 'questions/question.html', {
        'question': item, 'page_obj': paginate(Answer.objects.for_question(item), request),
    })


@require_GET
def ask(request):
    return render(request, 'questions/ask.html')
