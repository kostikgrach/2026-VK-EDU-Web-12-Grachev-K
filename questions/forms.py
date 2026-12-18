import re

from django import forms
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404

from core.forms import StyledFormMixin
from core.models import Profile
from .models import Answer, AnswerLike, Question, QuestionLike, Tag


class QuestionForm(StyledFormMixin, forms.ModelForm):
    title = forms.CharField(label='Заголовок', min_length=10, max_length=150)
    text = forms.CharField(label='Подробности', min_length=20, max_length=5000,
                           widget=forms.Textarea(attrs={'rows': 7}))
    tags = forms.CharField(label='Теги', max_length=194,
                           help_text='От 1 до 3 тегов через запятую. Буквы, цифры, дефис и подчёркивание.')

    class Meta:
        model = Question
        fields = ['title', 'text', 'tags']

    def __init__(self, *args, user, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_tags(self):
        names = list(dict.fromkeys(name.strip().lower() for name in self.cleaned_data['tags'].split(',') if name.strip()))
        if not 1 <= len(names) <= 3:
            raise ValidationError('Укажите от 1 до 3 разных тегов.')
        if any(len(name) > 64 or not re.fullmatch(r'[\w-]+', name) for name in names):
            raise ValidationError('Тег: до 64 символов, только буквы, цифры, дефис и подчёркивание.')
        return names

    def _save_m2m(self):
        tags = [Tag.objects.get_or_create(name=name)[0] for name in self.cleaned_data['tags']]
        self.instance.tags.set(tags)

    def save(self, commit=True):
        question = super().save(commit=False)
        question.author = self.user
        if commit:
            with transaction.atomic():
                Profile.objects.get_or_create(user=self.user)
                question.save()
                self._save_m2m()
        return question


class AnswerForm(StyledFormMixin, forms.ModelForm):
    text = forms.CharField(label='Текст ответа', min_length=20, max_length=5000,
                           widget=forms.Textarea(attrs={'rows': 6}))

    class Meta:
        model = Answer
        fields = ['text']

    def __init__(self, *args, user, question, **kwargs):
        self.user, self.question = user, question
        super().__init__(*args, **kwargs)

    def save(self, commit=True):
        answer = super().save(commit=False)
        answer.author, answer.question = self.user, self.question
        if commit:
            with transaction.atomic():
                Profile.objects.get_or_create(user=self.user)
                answer.save()
                from .notifications import notify_answer
                transaction.on_commit(lambda: notify_answer(answer.pk), robust=True)
        return answer


class VoteForm(forms.Form):
    value = forms.TypedChoiceField(choices=[(1, 'Нравится'), (-1, 'Не нравится')], coerce=int)

    def __init__(self, *args, user, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    @transaction.atomic
    def save(self):
        # Блокировка публикации сериализует параллельные голоса и отмены.
        item = get_object_or_404(self.target_model.objects.select_for_update(), pk=self.cleaned_data['id'].pk)
        lookup = {'user': self.user, self.target_field: item}
        vote = self.vote_model.objects.filter(**lookup).first()
        value = self.cleaned_data['value']
        if vote and vote.value == value:
            vote.delete()
            value = 0
        elif vote:
            vote.value = value
            vote.save(update_fields=['value'])
        else:
            self.vote_model.objects.create(**lookup, value=value)
        item.refresh_from_db(fields=['rating'])
        return {'id': item.pk, 'rating': item.rating, 'vote': value}


class QuestionVoteForm(VoteForm):
    id = forms.ModelChoiceField(queryset=Question.objects.all())
    target_model, vote_model, target_field = Question, QuestionLike, 'question'


class AnswerVoteForm(VoteForm):
    id = forms.ModelChoiceField(queryset=Answer.objects.all())
    target_model, vote_model, target_field = Answer, AnswerLike, 'answer'


class AcceptedAnswerForm(forms.Form):
    question = forms.ModelChoiceField(queryset=Question.objects.all())
    answer = forms.ModelChoiceField(queryset=Answer.objects.all())

    def __init__(self, *args, user, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned = super().clean()
        question, answer = cleaned.get('question'), cleaned.get('answer')
        if question and question.author_id != self.user.pk:
            raise ValidationError('Выбрать правильный ответ может только автор вопроса.', code='forbidden')
        if question and answer and answer.question_id != question.pk:
            raise ValidationError('Ответ относится к другому вопросу.')
        return cleaned

    @transaction.atomic
    def save(self):
        question = get_object_or_404(Question.objects.select_for_update(), pk=self.cleaned_data['question'].pk)
        if question.author_id != self.user.pk:
            raise PermissionDenied
        answer = get_object_or_404(Answer.objects.select_for_update(), pk=self.cleaned_data['answer'].pk, question=question)
        accepted = not answer.accepted
        Answer.objects.filter(question=question).exclude(pk=answer.pk).update(accepted=False)
        answer.accepted = accepted
        answer.save(update_fields=['accepted'])
        return {'question_id': question.pk, 'accepted_answer_id': answer.pk if accepted else None}
