from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.core.validators import FileExtensionValidator
from django.db import transaction

from .models import Profile

User = get_user_model()


class StyledFormMixin:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault('class', 'form-control')


class AvatarField(forms.ImageField):
    def __init__(self, **kwargs):
        kwargs.setdefault('label', 'Аватар')
        kwargs.setdefault('required', False)
        kwargs.setdefault('help_text', 'PNG, JPEG или WebP, не более 2 МБ.')
        kwargs.setdefault('validators', [FileExtensionValidator(['png', 'jpg', 'jpeg', 'webp'])])
        super().__init__(**kwargs)
        self.widget.attrs.setdefault('accept', 'image/png,image/jpeg,image/webp')

    def to_python(self, data):
        if data and data.size > 2 * 1024 * 1024:
            raise ValidationError('Размер аватара не должен превышать 2 МБ.')
        image = super().to_python(data)
        if image and image.image.format not in {'PNG', 'JPEG', 'WEBP'}:
            raise ValidationError('Выберите изображение PNG, JPEG или WebP.')
        return image


class LoginForm(StyledFormMixin, AuthenticationForm):
    error_messages = {
        'invalid_login': 'Неверный логин или пароль.',
        'inactive': 'Учётная запись отключена.',
    }


class SignupForm(StyledFormMixin, UserCreationForm):
    email = forms.EmailField(label='Электронная почта', max_length=254)
    first_name = forms.CharField(label='Имя', max_length=150)
    avatar = AvatarField()

    class Meta:
        model = User
        fields = ['username', 'email', 'first_name', 'password1', 'password2', 'avatar']
        labels = {'username': 'Логин'}

    def save(self, commit=True):
        user = super().save(commit=False)
        if commit:
            with transaction.atomic():
                user.save()
                Profile.objects.create(user=user, avatar=self.cleaned_data.get('avatar') or '')
        return user


class ProfileForm(StyledFormMixin, forms.ModelForm):
    email = forms.EmailField(label='Электронная почта', max_length=254)
    avatar = AvatarField()

    class Meta:
        model = User
        fields = ['username', 'email', 'avatar']
        labels = {'username': 'Никнейм'}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        try:
            self.profile = self.instance.profile
        except ObjectDoesNotExist:
            self.profile = Profile(user=self.instance)
        self.fields['avatar'].initial = self.profile.avatar

    def save(self, commit=True):
        user = super().save(commit=False)
        if commit:
            with transaction.atomic():
                user.save()
                avatar = self.cleaned_data.get('avatar')
                self.profile.avatar = '' if avatar is False else (avatar or '')
                self.profile.save()
        return user
