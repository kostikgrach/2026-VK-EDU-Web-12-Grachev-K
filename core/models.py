from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.db import models
from django.templatetags.static import static


def avatar_upload_to(instance, filename):
    return f'avatars/{uuid4().hex}{Path(filename).suffix.lower()}'


class ProfileQuerySet(models.QuerySet):
    def best(self):
        return self.select_related('user').order_by('-reputation', 'pk')


class Profile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                related_name='profile', verbose_name='пользователь')
    avatar = models.ImageField('аватар', upload_to=avatar_upload_to, blank=True)
    reputation = models.IntegerField('репутация', default=0, db_index=True)
    objects = ProfileQuerySet.as_manager()

    class Meta:
        verbose_name = 'профиль'
        verbose_name_plural = 'профили'

    @property
    def display_name(self):
        return self.user.get_full_name() or self.user.username

    @property
    def avatar_url(self):
        return self.avatar.url if self.avatar else static('core/img/avatar-0.svg')

    def __str__(self):
        return self.user.username
