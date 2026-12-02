"""Категории уровня выраженности шкал.

Методики формулируют уровни по-разному: «низкий», «слабо выражена»,
«незначимая», «редко», «социальная желательность» и т.д. Все эти
формулировки сводятся к небольшому набору категорий, чтобы подсветка в
веб-интерфейсе и в Excel была одинаковой.

Важно: категория описывает *степень выраженности*, а не «хорошо/плохо».
Например, низкий нейротизм и низкий альтруизм получают один и тот же
холодный цвет — клиническую оценку психолог делает сам.
"""

from typing import Dict, Optional

LOW_LABELS = frozenset({
    "очень низкий", "низкий", "ниже среднего",
    "не выражена", "слабо выражена", "слабо выражен",
    "незначимая", "низкая значимость", "редко",
    "не вызывает сомнений", "отвечал честно",
})

MID_LABELS = frozenset({
    "средний", "средняя", "средняя значимость",
    "умеренно выражен", "умеренно выражена",
    "выражен", "выражена", "иногда",
})

HIGH_LABELS = frozenset({
    "высокий", "очень высокий", "выше среднего",
    "высокая", "очень высокая", "высокая значимость",
    "заметно выражена", "очень выражена", "сильно выражена",
    "доминирующий", "часто", "очень часто", "почти всегда",
})

WARNING_LABELS = frozenset({"социальная желательность"})

# Описательные полюсы (экстраверсия/интроверсия и т.п.) не несут оценки.
NEUTRAL_LABELS = frozenset({
    "экстраверсия", "интроверсия", "нейротизм",
    "эмоциональная стабильность", "психотизм", "мягкосердечие",
})

# Цвета для Excel: светлая заливка и контрастный текст.
LEVEL_STYLES: Dict[str, Dict[str, str]] = {
    "low": {"fill": "E8EFFB", "font": "1E4E8C"},
    "mid": {"fill": "F2F4F7", "font": "475467"},
    "high": {"fill": "FFFAEB", "font": "93370B"},
    "warn": {"fill": "FEECEB", "font": "912018"},
    "neutral": {"fill": "FFFFFF", "font": "475467"},
}


def level_class(text: Optional[str]) -> str:
    """Возвращает категорию уровня: low/mid/high/warn/neutral.

    Неизвестные формулировки определяются по характерным частям слова —
    так добавление новой методики не «провалит» подсветку.
    """
    if not text:
        return "neutral"
    label = str(text).strip().lower().rstrip(".!")

    if label in WARNING_LABELS:
        return "warn"
    if label in LOW_LABELS or label in NEUTRAL_LABELS:
        return "low" if label in LOW_LABELS else "neutral"
    if label in MID_LABELS:
        return "mid"
    if label in HIGH_LABELS:
        return "high"

    if "желательност" in label:
        return "warn"
    if ("низк" in label or "слаб" in label or "не выражен" in label
            or "незначим" in label):
        return "low"
    if ("высок" in label or "сильно" in label or "заметно" in label
            or "доминирующ" in label or "почти всегда" in label):
        return "high"
    if "средн" in label or "умерен" in label:
        return "mid"
    return "neutral"


__all__ = ["level_class", "LEVEL_STYLES"]
