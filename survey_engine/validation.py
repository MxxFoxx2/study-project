"""Общие правила валидации данных респондента.

Используются и консольным интерфейсом (`console_ui`), и веб-интерфейсом
(`webapp`), чтобы формат номера группы был одинаковым в обоих местах.
"""

import re

# Формат номера группы: две заглавные буквы, две цифры, две цифры и буква.
# Пример: ИС-25-21С.
GROUP_PATTERN = re.compile(r"[А-ЯЁ]{2}-\d{2}-\d{2}[А-ЯЁ]")


def normalize_group(value: str) -> str:
    """Приводит введённую группу к верхнему регистру и убирает пробелы."""
    return (value or "").strip().upper()


def is_valid_group(value: str) -> bool:
    """Проверяет, соответствует ли группа формату «ИС-25-21С»."""
    return GROUP_PATTERN.fullmatch(normalize_group(value)) is not None