from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management.base import BaseCommand, CommandError
from django.db import DEFAULT_DB_ALIAS, DatabaseError, connections, transaction

from core.models import Profile
from questions.models import Answer, AnswerLike, Question, QuestionLike, Tag


class Command(BaseCommand):
    help = 'Очистить форум и обычных пользователей, сохранив персонал и суперпользователей.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--noinput', '--no-input', action='store_false', dest='interactive',
            help='Не запрашивать подтверждение удаления.',
        )
        parser.add_argument('--database', default=DEFAULT_DB_ALIAS)

    def handle(self, *args, **options):
        database = options['database']
        if database not in connections:
            raise CommandError(f'Неизвестное подключение к БД: {database}')
        connection = connections[database]
        if connection.vendor != 'postgresql':
            raise CommandError('Команда предназначена для PostgreSQL.')

        self.stdout.write(
            f"БД: {connection.settings_dict['NAME']} "
            f"({connection.settings_dict['HOST']}:{connection.settings_dict['PORT']}).\n"
            'Будут удалены все вопросы, ответы, теги, оценки и обычные пользователи с профилями.\n'
            'Сохранятся пользователи с is_staff=True или is_superuser=True, '
            'их пароли и профили; репутация обнулится.'
        )
        if options['interactive']:
            try:
                confirmed = input('Введите yes для подтверждения: ').strip() == 'yes'
            except (EOFError, KeyboardInterrupt):
                confirmed = False
            if not confirmed:
                self.stdout.write('Очистка отменена.')
                return

        models = (QuestionLike, AnswerLike, Answer, Question.tags.through, Question, Tag)
        tables = ', '.join(connection.ops.quote_name(model._meta.db_table) for model in models)
        try:
            with transaction.atomic(using=database):
                with connection.cursor() as cursor:
                    # Для миллионов строк TRUNCATE не вызывает сигнал удаления каждой оценки.
                    # Без CASCADE PostgreSQL защитит неизвестные зависимости от удаления.
                    cursor.execute("SET LOCAL lock_timeout = '5s'")
                    cursor.execute(f'TRUNCATE TABLE {tables} RESTART IDENTITY')
                User = get_user_model()
                _, deleted = User.objects.using(database).filter(
                    is_staff=False, is_superuser=False,
                ).delete()
                Profile.objects.using(database).update(reputation=0)
                from core.sidebar import BEST_MEMBERS_KEY, POPULAR_TAGS_KEY
                transaction.on_commit(lambda: cache.delete_many([BEST_MEMBERS_KEY, POPULAR_TAGS_KEY]), using=database)
        except DatabaseError as exc:
            raise CommandError(
                'Очистка не выполнена; изменения отменены. '
                'Проверьте доступность БД и отсутствие параллельной загрузки данных.'
            ) from exc

        self.stdout.write(self.style.SUCCESS(
            f'Форум очищен. Удалено обычных пользователей: {deleted.get(User._meta.label, 0)}. '
            'Персонал, суперпользователи и их профили сохранены.'
        ))
