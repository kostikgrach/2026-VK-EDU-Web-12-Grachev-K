import requests
from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail
from .models import Answer


@shared_task(autoretry_for=(requests.RequestException,), retry_backoff=True, max_retries=5)
def publish_new_answer(answer_id):
    answer = Answer.objects.filter(pk=answer_id).first()
    if answer is None:
        return
    response = requests.post(settings.CENTRIFUGO_API_URL,
        headers={'X-API-Key': settings.CENTRIFUGO_API_KEY}, timeout=5,
        json={'channel': f'questions:{answer.question_id}', 'data': {
            'answer_id': answer.pk, 'question_id': answer.question_id}})
    response.raise_for_status()
    if response.json().get('error'):
        raise requests.RequestException('Centrifugo rejected publication')


@shared_task(autoretry_for=(OSError,), retry_backoff=True, max_retries=5)
def email_new_answer(answer_id):
    answer = Answer.objects.select_related('question__author', 'author').filter(pk=answer_id).first()
    if answer is None or not answer.question.author.email:
        return
    title = ' '.join(answer.question.title.splitlines())
    send_mail(f'Новый ответ: {title}',
        f'{answer.author_name} ответил на ваш вопрос «{title}».\n\n'
        f'{answer.text}\n\n{settings.SITE_URL}{answer.get_absolute_url()}',
        settings.DEFAULT_FROM_EMAIL, [answer.question.author.email])
