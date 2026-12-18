from django.urls import path
from . import api, views

app_name = "questions"
urlpatterns = [
    path('api/questions/vote/', api.vote_question, name='vote_question'),
    path('api/answers/vote/', api.vote_answer, name='vote_answer'),
    path('api/answers/accept/', api.accept_answer, name='accept_answer'),
    path("", views.index, name="index"),
    path("hot/", views.hot, name="hot"),
    path("tag/<str:tag>/", views.tag, name="tag"),
    path("question/<int:question_id>/", views.question, name="question"),
    path("ask/", views.ask, name="ask"),
]
