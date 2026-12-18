from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import DatabaseError
from django.db.migrations.recorder import MigrationRecorder
from django.test import TransactionTestCase

from core.models import Profile
from questions.models import Answer, AnswerLike, Question, QuestionLike, Tag


class ClearForumTests(TransactionTestCase):
    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_superuser('clear-admin', password='test-password')
        self.member = User.objects.create_user('clear-member', password='member-password')
        self.staff = User.objects.create_user('clear-staff', is_staff=True)
        self.superuser = User.objects.create_user('clear-superuser', is_superuser=True, is_staff=False)
        self.inactive_member = User.objects.create_user('clear-inactive', is_active=False)
        Profile.objects.create(user=self.admin, avatar='avatars/preserved.png', reputation=7)
        Profile.objects.create(user=self.member, reputation=3)
        Profile.objects.create(user=self.staff, avatar='avatars/staff.png', reputation=4)
        Profile.objects.create(user=self.superuser, reputation=5)
        self.question = Question.objects.create(author=self.admin, title='Вопрос', text='Текст')
        tag = Tag.objects.create(name='rag')
        self.question.tags.add(tag)
        answer = Answer.objects.create(author=self.member, question=self.question, text='Ответ')
        QuestionLike.objects.create(user=self.member, question=self.question, value=1)
        AnswerLike.objects.create(user=self.admin, answer=answer, value=1)

    def test_confirmed_clear_preserves_admins_and_deletes_regular_users(self):
        self.client.force_login(self.admin)
        password_hash = self.admin.password
        migrations = MigrationRecorder.Migration.objects.count()
        with patch('builtins.input', return_value='yes'):
            call_command('clear_forum', stdout=StringIO())

        for model in (Question, Answer, Tag, QuestionLike, AnswerLike, Question.tags.through):
            self.assertEqual(model.objects.count(), 0)
        self.assertEqual(
            set(get_user_model().objects.values_list('pk', flat=True)),
            {self.admin.pk, self.staff.pk, self.superuser.pk},
        )
        self.assertEqual(Profile.objects.count(), 3)
        self.assertFalse(get_user_model().objects.filter(pk=self.member.pk).exists())
        self.assertFalse(get_user_model().objects.filter(pk=self.inactive_member.pk).exists())
        self.assertFalse(Profile.objects.filter(user_id=self.member.pk).exists())
        self.assertFalse(Profile.objects.exclude(reputation=0).exists())
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.password, password_hash)
        self.assertTrue(self.admin.is_superuser and self.admin.is_staff and self.admin.is_active)
        self.assertEqual(self.admin.profile.avatar.name, 'avatars/preserved.png')
        self.staff.refresh_from_db()
        self.superuser.refresh_from_db()
        self.assertTrue(self.staff.is_staff)
        self.assertFalse(self.staff.is_superuser)
        self.assertTrue(self.superuser.is_superuser)
        self.assertFalse(self.superuser.is_staff)
        self.assertEqual(self.staff.profile.avatar.name, 'avatars/staff.png')
        self.assertEqual(MigrationRecorder.Migration.objects.count(), migrations)
        self.assertEqual(self.client.get('/admin/').status_code, 200)
        new_question = Question.objects.create(author=self.staff, title='Новый', text='Текст')
        self.assertEqual(new_question.pk, 1)

    def test_declined_clear_does_not_change_data(self):
        with patch('builtins.input', return_value='no'):
            output = StringIO()
            call_command('clear_forum', stdout=output)
        self.assertIn('отменена', output.getvalue())
        self.assertEqual(Question.objects.count(), 1)
        self.assertEqual(Answer.objects.count(), 1)
        self.assertEqual(QuestionLike.objects.count(), 1)
        self.assertEqual(AnswerLike.objects.count(), 1)
        self.assertEqual(get_user_model().objects.count(), 5)
        self.assertEqual(Profile.objects.count(), 4)
        self.assertTrue(Profile.objects.filter(reputation__gt=0).exists())

    def test_noinput_allows_scripted_and_repeated_cleanup(self):
        with patch('builtins.input', side_effect=AssertionError('Unexpected prompt')):
            for _ in range(2):
                call_command('clear_forum', interactive=False, stdout=StringIO())
        self.assertEqual(Question.objects.count(), 0)
        self.assertEqual(get_user_model().objects.count(), 3)

    def test_failure_after_truncate_rolls_back_deletion(self):
        with patch.object(Profile.objects, 'using', side_effect=DatabaseError('Test failure')):
            with self.assertRaises(CommandError):
                call_command('clear_forum', interactive=False, stdout=StringIO())
        self.assertEqual(Question.objects.count(), 1)
        self.assertEqual(Answer.objects.count(), 1)
        self.assertEqual(Tag.objects.count(), 1)
        self.assertEqual(QuestionLike.objects.count(), 1)
        self.assertEqual(AnswerLike.objects.count(), 1)
        self.assertEqual(get_user_model().objects.count(), 5)
        self.assertTrue(get_user_model().objects.filter(pk=self.member.pk).exists())
        self.assertEqual(Profile.objects.count(), 4)
        self.assertTrue(Profile.objects.filter(reputation__gt=0).exists())
