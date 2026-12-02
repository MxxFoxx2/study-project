"""Человекочитаемые представления служебных значений.

Используется и движком при выгрузке в Excel, и веб-интерфейсом через
Jinja-фильтры: статусы и даты выглядят одинаково во всех отчётах.
"""

from datetime import datetime
from typing import Any

STATUS_LABELS = {
    "completed": "завершён",
    "in_progress": "в процессе",
    "not_started": "не начат",
    "interrupted": "прерван",
    "error": "ошибка",
}


def status_label(value: Any) -> str:
    """Внутренний статус ('completed') → русская подпись для человека."""
    if value is None or value == "":
        return "—"
    text = str(value)
    return STATUS_LABELS.get(text.lower(), text)


def human_datetime(value: Any) -> str:
    """ISO-строку или datetime → '24.11.2026 14:27' без микросекунд."""
    if not value:
        return "—"
    if isinstance(value, datetime):
        return value.strftime("%d.%m.%Y %H:%M")
    text = str(value)
    try:
        return datetime.fromisoformat(text).strftime("%d.%m.%Y %H:%M")
    except ValueError:
        return text


def human_group(metadata: Any) -> str:
    """Достать группу из метаданных респондента, не показывая сам dict."""
    if isinstance(metadata, dict):
        return str(metadata.get("group", "") or "")
    text = str(metadata or "")
    return text.split(":", 1)[1].strip() if ":" in text else text


__all__ = ["status_label", "human_datetime", "human_group", "STATUS_LABELS"]
