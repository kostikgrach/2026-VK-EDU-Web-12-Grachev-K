from django.http import Http404
from django.shortcuts import render
from django.views.decorators.http import require_GET

from core.utils import paginate
from .data import ANSWERS, QUESTIONS


def _listing(request, template, objects, **context):
    query = request.GET.get("q", "").strip()[:150]
    if query:
        needle = query.casefold()
        objects = [question for question in objects if needle in (
            question["title"] + " " + question["text"]
        ).casefold()]
    page = paginate(objects, request)
    return render(request, template, {
        "page_obj": page, "search_query": query,
        "pagination_query": query, **context,
    })


@require_GET
def index(request):
    return _listing(request, "questions/index.html", sorted(
        QUESTIONS, key=lambda question: question["id"], reverse=True
    ), active_tab="new")


@require_GET
def hot(request):
    return _listing(request, "questions/hot.html", sorted(
        QUESTIONS, key=lambda question: (question["votes"], question["id"]), reverse=True
    ), active_tab="hot")


@require_GET
def tag(request, tag):
    objects = [question for question in QUESTIONS if tag in question["tags"]]
    objects.sort(key=lambda question: (question["votes"], question["id"]), reverse=True)
    return _listing(request, "questions/tag.html", objects, selected_tag=tag)


@require_GET
def question(request, question_id):
    item = next((item for item in QUESTIONS if item["id"] == question_id), None)
    if item is None:
        raise Http404("Вопрос не найден")
    answers = sorted(
        [answer for answer in ANSWERS if answer["question_id"] == question_id],
        key=lambda answer: (-answer["votes"], answer["id"]),
    )
    return render(request, "questions/question.html", {
        "question": item, "page_obj": paginate(answers, request),
    })


@require_GET
def ask(request):
    return render(request, "questions/ask.html")
