from datetime import timedelta
from functools import wraps

import jwt
from django.conf import settings
from django.core.exceptions import NON_FIELD_ERRORS, PermissionDenied
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404
from django.template.loader import render_to_string
from django.utils import timezone
from django.views.decorators.http import require_GET

from core.utils import paginate
from .forms import AcceptedAnswerForm, AnswerVoteForm, QuestionVoteForm
from .models import Answer, Question


def api_post(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if request.method != 'POST':
            return JsonResponse({'error': 'Используйте метод POST.'}, status=405, headers={'Allow': 'POST'})
        if not request.user.is_authenticated:
            return JsonResponse({'error': 'Войдите, чтобы выполнить действие.'}, status=401)
        return view(request, *args, **kwargs)
    return wrapper


def _submit(request, form_class):
    form = form_class(request.POST, user=request.user)
    if not form.is_valid():
        status = 403 if form.has_error(NON_FIELD_ERRORS, code='forbidden') else 400
        return JsonResponse({'error': 'Не удалось выполнить действие.', 'errors': form.errors.get_json_data()}, status=status)
    try:
        return JsonResponse(form.save())
    except Http404:
        return JsonResponse({'error': 'Публикация не найдена.'}, status=404)
    except PermissionDenied:
        return JsonResponse({'error': 'Только автор вопроса может выбрать правильный ответ.'}, status=403)


@api_post
def vote_question(request):
    return _submit(request, QuestionVoteForm)


@api_post
def vote_answer(request):
    return _submit(request, AnswerVoteForm)


@api_post
def accept_answer(request):
    return _submit(request, AcceptedAnswerForm)


@require_GET
def suggestions(request):
    query = request.GET.get('q', '').strip()[:150]
    results = Question.objects.search(query).values('pk', 'title')[:8] if len(query) >= 2 else []
    return JsonResponse({'results': [{'title': q['title'], 'url': f"/question/{q['pk']}/"} for q in results]})


@require_GET
def connection_token(request):
    if not settings.CENTRIFUGO_TOKEN_SECRET:
        return JsonResponse({'error': 'Обновления временно недоступны.'}, status=503)
    token = jwt.encode({'sub': str(request.user.pk) if request.user.is_authenticated else 'guest',
                        'exp': timezone.now() + timedelta(minutes=10)},
                       settings.CENTRIFUGO_TOKEN_SECRET, algorithm='HS256')
    response = JsonResponse({'token': token})
    response['Cache-Control'] = 'no-store'
    return response


@require_GET
def answer_fragment(request, question_id, answer_id):
    question = get_object_or_404(Question, pk=question_id)
    answer = get_object_or_404(Answer.objects.for_question(question).with_vote(request.user), pk=answer_id)
    page_obj = paginate(Answer.objects.for_question(question), request)
    return JsonResponse({
        'id': answer.pk,
        'html': render_to_string('questions/includes/answer_card.html',
                                {'answer': answer, 'question': question}, request=request),
        'total': page_obj.paginator.count,
        'pagination': render_to_string('includes/pagination.html', {'page_obj': page_obj}, request=request),
        'url': answer.get_absolute_url(),
    })
