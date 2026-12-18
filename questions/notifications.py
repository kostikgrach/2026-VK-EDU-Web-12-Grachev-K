import logging
from .tasks import email_new_answer, publish_new_answer

logger = logging.getLogger(__name__)


def notify_answer(answer_id):
    for task in (publish_new_answer, email_new_answer):
        try:
            task.delay(answer_id)
        except Exception:
            logger.exception('Не удалось поставить уведомление об ответе %s в очередь', answer_id)
