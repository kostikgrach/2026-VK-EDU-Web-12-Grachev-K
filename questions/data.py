"""Детерминированные данные-заглушки для ДЗ2. Запросов к БД здесь нет."""
import json
from pathlib import Path

_SEED = json.loads(Path(__file__).with_name("fixtures.json").read_text())
QUESTIONS = []
for number in range(1, 46):
    original = _SEED[(number - 1) % len(_SEED)]
    question = {**original, "id": number, "tags": list(original["tags"])}
    if number > len(_SEED):
        question["title"] = f"{original['title']} · обсуждение {number}"
        question["votes"] = (number * 7) % 53
        question["time"] = f"{number} часов назад"
    # ID задаёт порядок добавления; на главной новые записи расположены первыми.
    question["answers"] = 23 if number == 1 else 0
    QUESTIONS.append(question)

_ANSWER_TEXTS = [
    "Начните с отдельной оценки поиска: составьте набор вопросов с размеченными релевантными фрагментами. Попросите модель указывать источники и сообщать, когда данных недостаточно. Затем проверьте ответы на тестовом наборе.",
    "Сохраняйте найденные фрагменты вместе с ответом. Так проще увидеть, где возникла ошибка: на этапе поиска или генерации. Отдельно проверьте вопросы, ответа на которые в базе нет.",
    "Проверьте разбиение документов. Заголовок и содержание могут оказаться в разных фрагментах. Сравните несколько вариантов на одном наборе вопросов.",
]
ANSWERS = [
    {
        "id": number,
        "question_id": 1,
        "text": _ANSWER_TEXTS[(number - 1) % 3],
        "author": _SEED[number % len(_SEED)]["author"],
        "avatar": _SEED[number % len(_SEED)]["avatar"],
        "votes": 50 - number,
        "accepted": number == 1,
        "time": f"{number} часов назад",
    }
    for number in range(1, 24)
]
