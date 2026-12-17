from functools import wraps

from django.core.exceptions import NON_FIELD_ERRORS, PermissionDenied
from django.http import Http404, JsonResponse

from .forms import AcceptedAnswerForm, AnswerVoteForm, QuestionVoteForm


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
