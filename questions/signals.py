"""Обычные записи голосов обновляют кэш рейтинга; bulk-генератор делает это пакетно."""
from django.db.models import F
from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver

from core.models import Profile
from .models import Answer, AnswerLike, Question, QuestionLike


def target(sender):
    return (Question, 'question_id') if sender is QuestionLike else (Answer, 'answer_id')


def adjust(model, entity_id, delta, using):
    if not delta:
        return
    entity = model.objects.using(using).filter(pk=entity_id)
    author_id = entity.values_list('author_id', flat=True).first()
    entity.update(rating=F('rating') + delta)
    if author_id is not None:
        Profile.objects.using(using).filter(user_id=author_id).update(reputation=F('reputation') + delta)


@receiver(pre_save, sender=QuestionLike)
@receiver(pre_save, sender=AnswerLike)
def remember_vote(sender, instance, using, **kwargs):
    _, field = target(sender)
    instance._previous_vote = sender.objects.using(using).filter(pk=instance.pk).values_list(
        field, 'value').first() if instance.pk else None


@receiver(post_save, sender=QuestionLike)
@receiver(post_save, sender=AnswerLike)
def update_rating(sender, instance, using, **kwargs):
    model, field = target(sender)
    old = getattr(instance, '_previous_vote', None)
    current_id = getattr(instance, field)
    if old and old[0] == current_id:
        adjust(model, current_id, instance.value - old[1], using)
    else:
        if old:
            adjust(model, old[0], -old[1], using)
        adjust(model, current_id, instance.value, using)


@receiver(post_delete, sender=QuestionLike)
@receiver(post_delete, sender=AnswerLike)
def delete_rating(sender, instance, using, **kwargs):
    model, field = target(sender)
    adjust(model, getattr(instance, field), -instance.value, using)
