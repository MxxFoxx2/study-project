"""Общие типы данных для Этапа 2."""

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
from ..contracts import AnswerType, QuestionDirection


@dataclass
class AnswerOption:
    key: str
    label: str
    points: int


@dataclass
class AnswerSpec:
    """Описание шкалы ответа и допустимых вариантов."""
    options: List[AnswerOption]  # все допустимые (key, label, points)
    short_hint: str = ""


@dataclass
class ScaleSpec:
    """Описание шкалы методики."""
    scale_id: int
    name: str
    items: List[int]  # номера вопросов (локальные индексы)
    max_score: int
    bands: Tuple[Tuple[float, str], ...] = ()  # (доля максимума, текст)
    kind: str = "sum"  # "sum" | "mean" | "derived"
    # для derived:
    formula_left: Optional[List[int]] = None
    formula_op: str = "+"  # "+" | "-"
    formula_right: Optional[List[int]] = None
    min_score: int = 0


@dataclass
class MethodologySpec:
    """Полное описание методики для движка."""
    id: int
    name: str
    spectrum_id: int
    # ответы
    answer_spec: AnswerSpec
    reverse_items: List[int] = None  # пункты с обратным ключом
    # шкалы
    scales: List[ScaleSpec] = None
    # ключи совпадения (1 балл при совпадении raw)
    match_keys: Dict[int, Dict[str, str]] = None  # item -> {scale_id: expected_raw}
    # для методик 4,9: per-item per-scale ключи
    multi_keys: Dict[int, Dict[str, str]] = None  # item -> {scale_id: expected_raw}
    # текст инструкции методики (ТЗ, этап 1); пусто — движок покажет
    # общую инструкцию спектра
    instruction: str = ""


# ---------- Статическая спецификация ввода по методикам ----------

# M1: + / - / 0 (да/нет/не знаю)
ANS_M1 = AnswerSpec(
    options=[
        AnswerOption("+", "да (+)", 0),   # балл зависит от ключа (match_keys)
        AnswerOption("-", "нет (-)", 0),
        AnswerOption("0", "не знаю (0)", 0),
    ],
    short_hint="+ (да), - (нет), 0 (не знаю)"
)

# M2, M5, M17, M18, M19: 1..5 (не выражена...очень выражена)
ANS_5 = AnswerSpec(
    options=[
        AnswerOption("1", "1 — не выражена", 1),
        AnswerOption("2", "2 — скорее не выражена", 2),
        AnswerOption("3", "3 — выражена", 3),
        AnswerOption("4", "4 — заметно выражена", 4),
        AnswerOption("5", "5 — очень выражена", 5),
    ],
    short_hint="1–5"
)

# M3: 1..4 (плохо..отлично)
ANS_4_QUALITY = AnswerSpec(
    options=[
        AnswerOption("1", "1 — плохо", 1),
        AnswerOption("2", "2 — удовлетворительно", 2),
        AnswerOption("3", "3 — хорошо", 3),
        AnswerOption("4", "4 — отлично", 4),
    ],
    short_hint="1–4"
)

# M4: а/б/в/г (балл считается по ключам CRT-r/CRT-i)
ANS_CHOICE4 = AnswerSpec(
    options=[
        AnswerOption("а", "а", 0),
        AnswerOption("б", "б", 0),
        AnswerOption("в", "в", 0),
        AnswerOption("г", "г", 0),
    ],
    short_hint="а / б / в / г"
)

# M6: частота 1..4
ANS_FREQ4 = AnswerSpec(
    options=[
        AnswerOption("1", "1 — нет", 1),
        AnswerOption("2", "2 — изредка", 2),
        AnswerOption("3", "3 — иногда", 3),
        AnswerOption("4", "4 — часто", 4),
    ],
    short_hint="1 (нет), 2 (изредка), 3 (иногда), 4 (часто)"
)

# M7: -3..3 (7 баллов)
ANS_7_SCALE = AnswerSpec(
    options=[
        AnswerOption("-3", "-3 — совсем, категорически не верно", 0),
        AnswerOption("-2", "-2 — неверно", 1),
        AnswerOption("-1", "-1 — скорее неверно", 2),
        AnswerOption("0", "0 — затрудняюсь", 3),
        AnswerOption("1", "1 — скорее верно", 4),
        AnswerOption("2", "2 — да, чаще всего", 5),
        AnswerOption("3", "3 — абсолютно верно", 6),
    ],
    short_hint="от -3 до 3"
)

# M8: 1..5 (совершенно не согласен..совершенно согласен)
ANS_5_AGREE = AnswerSpec(
    options=[
        AnswerOption("1", "1 — совершенно не согласен", 1),
        AnswerOption("2", "2 — скорее не согласен", 2),
        AnswerOption("3", "3 — не знаю", 3),
        AnswerOption("4", "4 — скорее согласен", 4),
        AnswerOption("5", "5 — совершенно согласен", 5),
    ],
    short_hint="1–5"
)

# M9: верно/неверно знаками + / - (ключ методики записан в этих же знаках)
ANS_YESNO = AnswerSpec(
    options=[
        AnswerOption("+", "верно (+)", 0),
        AnswerOption("-", "неверно (-)", 0),
    ],
    short_hint="+ (верно) / - (неверно)"
)

# M10: да/иногда/нет
ANS_10 = AnswerSpec(
    options=[
        AnswerOption("да", "да", 2),
        AnswerOption("иногда", "иногда", 1),
        AnswerOption("нет", "нет", 0),
    ],
    short_hint="да / иногда / нет"
)

# M11: 0..4 (никогда..всегда)
ANS_FREQ5 = AnswerSpec(
    options=[
        AnswerOption("0", "0 — никогда", 0),
        AnswerOption("1", "1 — редко", 1),
        AnswerOption("2", "2 — иногда", 2),
        AnswerOption("3", "3 — часто", 3),
        AnswerOption("4", "4 — всегда", 4),
    ],
    short_hint="0 (никогда), 1 (редко), 2 (иногда), 3 (часто), 4 (всегда)"
)

# M13: 1..7 биполярная (3 2 1 0 1 2 3).
# Обработка переводит ответ в шкалу 1..7 (7 = полюс наличия цели);
# обратные пункты (2,5,6,7,10,13,14,15,18,19,20) движок развернёт сам.
ANS_13 = AnswerSpec(
    options=[
        AnswerOption("1", "1 — полностью левое", 1),
        AnswerOption("2", "2 — скорее левое", 2),
        AnswerOption("3", "3 — слегка левое", 3),
        AnswerOption("4", "4 — оба равно", 4),
        AnswerOption("5", "5 — слегка правое", 5),
        AnswerOption("6", "6 — скорее правое", 6),
        AnswerOption("7", "7 — полностью правое", 7),
    ],
    short_hint="1 (левое) .. 7 (правое)"
)

# M14: А/Б/В/Г
ANS_14 = AnswerSpec(
    options=[
        AnswerOption("А", "А — Действие", 0),
        AnswerOption("Б", "Б — Люди", 0),
        AnswerOption("В", "В — Процесс", 0),
        AnswerOption("Г", "Г — Идеи", 0),
    ],
    short_hint="А / Б / В / Г"
)

# M16: 1..7
ANS_16 = AnswerSpec(
    options=[
        AnswerOption("1", "1 — абсолютно не согласен", 1),
        AnswerOption("2", "2 — в высокой степени не согласен", 2),
        AnswerOption("3", "3 — скорее не согласен", 3),
        AnswerOption("4", "4 — ни то, ни другое", 4),
        AnswerOption("5", "5 — скорее согласен", 5),
        AnswerOption("6", "6 — в высокой степени согласен", 6),
        AnswerOption("7", "7 — абсолютно согласен", 7),
    ],
    short_hint="1–7"
)

# M20: 1..4
ANS_20 = AnswerSpec(
    options=[
        AnswerOption("1", "1 — совсем не согласен", 1),
        AnswerOption("2", "2 — скорее не согласен", 2),
        AnswerOption("3", "3 — скорее согласен", 3),
        AnswerOption("4", "4 — полностью согласен", 4),
    ],
    short_hint="1–4"
)

# М15: свободный текст
ANS_15 = AnswerSpec(
    options=[],
    short_hint="текст (обоснование обязательно)"
)

# Маппинг методика -> AnswerSpec
ANSWER_SPECS = {
    1: ANS_M1, 2: ANS_5, 3: ANS_4_QUALITY, 4: ANS_CHOICE4, 5: ANS_5,
    6: ANS_FREQ4, 7: ANS_7_SCALE, 8: ANS_5_AGREE, 9: ANS_YESNO, 10: ANS_10,
    11: ANS_FREQ5, 12: ANS_5, 13: ANS_13, 14: ANS_14, 15: ANS_15,
    16: ANS_16, 17: ANS_5, 18: ANS_5, 19: ANS_5, 20: ANS_20,
}