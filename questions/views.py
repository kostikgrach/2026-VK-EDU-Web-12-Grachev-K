from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_http_methods

from core.utils import paginate
from .forms import AnswerForm, QuestionForm
from .models import Answer, Question, Tag


def _listing(request, template, queryset, **context):
    query = request.GET.get('q', '').strip()[:150]
    return render(request, template, {
        'page_obj': paginate(queryset.search(query).with_vote(request.user), request),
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


@require_http_methods(['GET', 'POST'])
def question(request, question_id):
    item = get_object_or_404(Question.objects.for_display().with_vote(request.user), pk=question_id)
    if request.method == 'POST' and not request.user.is_authenticated:
        return redirect_to_login(request.get_full_path())
    form = AnswerForm(request.POST if request.method == 'POST' else None, user=request.user, question=item)
    if request.method == 'POST' and form.is_valid():
        return redirect(form.save())
    return render(request, 'questions/question.html', {
        'question': item, 'page_obj': paginate(Answer.objects.for_question(item).with_vote(request.user), request),
        'form': form, 'websocket_path': settings.CENTRIFUGO_WS_PATH,
    })


@login_required
@require_http_methods(['GET', 'POST'])
def ask(request):
    form = QuestionForm(request.POST if request.method == 'POST' else None, user=request.user)
    if request.method == 'POST' and form.is_valid():
        return redirect(form.save())
    return render(request, 'questions/ask.html', {'form': form})
