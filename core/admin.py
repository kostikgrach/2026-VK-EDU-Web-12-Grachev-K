from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin

from .models import Profile


class ProfileInline(admin.StackedInline):
    model = Profile
    extra = 0
    max_num = 1
    can_delete = False


admin.site.unregister(get_user_model())


@admin.register(get_user_model())
class ForumUserAdmin(UserAdmin):
    inlines = [ProfileInline]


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ['user', 'reputation', 'avatar']
    search_fields = ['user__username', 'user__email', 'user__first_name', 'user__last_name']
    list_filter = ['user__is_active', 'user__is_staff']
    raw_id_fields = ['user']
    list_select_related = ['user']


admin.site.site_header = 'Администрирование НейроФорума'
admin.site.site_title = 'НейроФорум'
admin.site.index_title = 'Управление форумом'
