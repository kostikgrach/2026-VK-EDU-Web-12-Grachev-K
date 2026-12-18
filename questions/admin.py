from django.contrib import admin
from django.contrib.admin.widgets import ForeignKeyRawIdWidget

from .models import Answer, AnswerLike, Question, QuestionLike, Tag


class InlineAuthorWidget(ForeignKeyRawIdWidget):
    def label_and_url_for_value(self, value):
        # Стандартная подпись raw-id запрашивает User отдельно для каждой строки inline.
        return '', ''


class AnswerInline(admin.TabularInline):
    model = Answer
    extra = 0
    raw_id_fields = ['author']
    fields = ['author', 'text', 'accepted', 'created_at']
    show_change_link = True

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'author':
            kwargs['widget'] = InlineAuthorWidget(db_field.remote_field, self.admin_site, using=kwargs.get('using'))
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def get_queryset(self, request):
        return super().get_queryset(request).select_related('author')


class TagInitialFilter(admin.SimpleListFilter):
    title = 'первая буква'
    parameter_name = 'initial'

    def lookups(self, request, model_admin):
        return [(letter, letter.upper()) for letter in 'alprанпэ']

    def queryset(self, request, queryset):
        return queryset.filter(name__istartswith=self.value()) if self.value() else queryset


@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    list_display = ['name', 'id']
    search_fields = ['name']
    list_filter = [TagInitialFilter]


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ['title', 'author', 'rating', 'created_at']
    search_fields = ['title', 'text', 'author__username']
    list_filter = ['created_at']
    list_select_related = ['author']
    raw_id_fields = ['author']
    autocomplete_fields = ['tags']
    readonly_fields = ['rating']
    inlines = [AnswerInline]


@admin.register(Answer)
class AnswerAdmin(admin.ModelAdmin):
    list_display = ['id', 'question', 'author', 'rating', 'accepted', 'created_at']
    search_fields = ['text', 'question__title', 'author__username']
    list_filter = ['accepted', 'created_at']
    list_select_related = ['question', 'author']
    raw_id_fields = ['question', 'author']
    readonly_fields = ['rating']


class LikeAdmin(admin.ModelAdmin):
    list_filter = ['value', 'created_at']
    list_select_related = True


@admin.register(QuestionLike)
class QuestionLikeAdmin(LikeAdmin):
    list_display = ['id', 'user', 'question', 'value', 'created_at']
    search_fields = ['user__username', 'question__title']
    raw_id_fields = ['user', 'question']


@admin.register(AnswerLike)
class AnswerLikeAdmin(LikeAdmin):
    list_display = ['id', 'user', 'answer', 'value', 'created_at']
    search_fields = ['user__username', 'answer__text']
    raw_id_fields = ['user', 'answer']
