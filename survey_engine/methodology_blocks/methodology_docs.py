# -*- coding: utf-8 -*-
"""Генератор документации по методикам (Этап 2, роль «Разработчик документации»).

Материалы требуют: «Описать методику: какие вопросы, как считаются баллы,
как интерпретируются результаты», «Подготовить примеры: „Если пользователь
ответил так-то, то результат будет таким-то“», «Описать известные ограничения
и допущения».

Документ собирается из живого кода (`scales.py`, `blocks.py`, `items*.py`,
`instructions.py`), поэтому примеры расчёта — это фактический вывод
подсчёта, а не пересказ. Запуск:

    python -m survey_engine.methodology_blocks.methodology_docs
"""

from typing import Dict, List, Tuple

from ..contracts import Answer, Question, QuestionDirection
from .factory import METHOD_NAMES, SPECTRA_CONFIG, create_all_blocks, _default_kind
from .instructions import INSTRUCTIONS, AUTHORED_INSTRUCTIONS
from .spec import ANSWER_SPECS
from .scales import SCALES, DERIVED, REVERSE, MATCH_KEYS


# Ограничения и допущения по методикам (из разбора источников и обсуждений).
NOTES: Dict[int, List[str]] = {
    1: [
        "Балл начисляется только за совпадение с ключом («+» или «-»); ответ "
        "«0» (не знаю) балла не даёт.",
        "Каждый пункт входит в одну шкалу; всего 6 шкал по 5 пунктов.",
    ],
    2: [
        "Пункты 2, 3, 4, 14 — обратные: движок разворачивает балл по формуле "
        "(max + min) − балл.",
        "Максимум шкалы равен числу её пунктов (5, 14 и 15).",
    ],
    3: [
        "Общий балл — сумма по 10 пунктам (диапазон 10..40), субшкалы считаются "
        "по своим пунктам.",
    ],
    4: [
        "Шкалы CRT-r и CRT-i считаются по 1 баллу за совпадение с ключом.",
        "Максимум CRT-r в коде — 10 (по ключу из 10 пунктов), хотя в шапке "
        "источника «максимум 20 баллов». Решение принято командой: оставляем "
        "10; вопрос снят с повестки (см. `ГОТОВНОСТЬ_ТЗ_ЭТАПЫ_1_2.md`).",
    ],
    5: [
        "Баллы суммируются по 5 шкалам; прямых и обратных пунктов нет.",
    ],
    6: [
        "Четыре категории частоты: «нет», «изредка», «иногда», «часто».",
        "Инструкция в источнике состоит только из шкалы — полного текста нет.",
    ],
    7: [
        "Вопросы существуют в источнике как растровые изображения, текст "
        "восстановлен по ним.",
        "Пункты 4, 18 и 23 сверены с изображениями оригинала (13.11.2026): "
        "п. 4 в источнике «(например, рану)», п. 18 — «принесет» (без «ё»); "
        "написание приведено к источнику.",
        "Шкала лжи считается отдельно, в общий результат не входит.",
    ],
    8: [
        "Баллы суммируются по 7 шкалам, обратных пунктов нет.",
    ],
    9: [
        "Источник — Word 97-2003 (`.doc`); текст и ключи извлечены разбором "
        "документа, ключи сверены с блоком «Ключ к методике» из оригинала.",
        "Один пункт может входить сразу в несколько шкал (53 из 57 пунктов "
        "охвачены ключами).",
    ],
    10: [
        "Ответы «да / иногда / нет» дают 2 / 1 / 0 баллов.",
        "Максимум каждой из трёх шкал — 30 баллов (15 пунктов).",
    ],
    11: [
        "Ответы «никогда / редко / иногда / часто / всегда» дают 0..4 балла.",
        "Интегральный показатель — сумма по всем 12 пунктам.",
    ],
    12: [
        "Балл шкалы — среднее арифметическое по пунктам (округление до двух "
        "знаков). Правило зашито в код; решение принято командой, вопрос снят "
        "с повестки (см. `ГОТОВНОСТЬ_ТЗ_ЭТАПЫ_1_2.md`).",
    ],
    13: [
        "Полюсная шкала «3 2 1 0 1 2 3» кодируется как 1..7, где 4 — «оба "
        "утверждения равны».",
        "11 пунктов — обратные: они разворачиваются движком.",
        "Инструкция источника описывает бумажную шкалу «1, 2, 3 / 0», в "
        "интерфейс добавлена поясняющая строка про 1..7; решение принято "
        "командой, вопрос снят с повестки.",
    ],
    14: [
        "В каждой паре только две буквы из А/Б/В/Г, и буква однозначно задаёт "
        "стиль: А — «Действие», Б — «Люди», В — «Процесс», Г — «Идеи».",
        "Интерфейс показывает и принимает только буквы своей пары; ввод "
        "приводится к заглавной букве.",
        "Источник: стиль с 4 и более баллами (из 5 возможных по этой шкале) — "
        "доминирующий; при равенстве (например, 3 и 3) респондент «совмещает "
        "обе стратегии». В отчёте это видно по равным баллам двух шкал, "
        "отдельного текста о совмещении нет.",
    ],
    15: [
        "Тексты заданий и ключ сверены с обновлённым источником "
        "`Методика/Методика 15.docx` (25.11.2026).",
        "Под-вопросы источника (а, б, в, а.1 и т.п.) включены в текст задания; "
        "ответ сохраняется одним текстовым ответом на задание.",
        "Ответы текстовые, автооцениваемых шкал нет: текст сохраняется "
        "дословно до разметки психологом.",
        "Ключ в источнике есть: 1 балл за правильный ответ, 2 балла — за "
        "правильное обоснование, максимальная сумма — 46 баллов; баллы "
        "проставляет психолог, автоматического подсчёта нет.",
        "Проверяемые категории умений (6 категорий на 15 заданий) и правило "
        "оценки категории приведены в разделе «Ключи и формула подсчёта».",
    ],
    16: [
        "Шкала 1..7, 9 пунктов — обратные.",
        "Максимум шкалы — 126 баллов (18 пунктов).",
    ],
    17: [
        "Индекс общей адаптивности (ИОАД) — производная шкала: разность сумм "
        "по двум базовым шкалам.",
    ],
    18: [
        "Баллы суммируются по 5 шкалам, обратных пунктов нет.",
    ],
    19: [
        "Баллы суммируются по 9 шкалам, обратных пунктов нет.",
    ],
    20: [
        "ВЭИ, МЭИ и ОЭИ — производные шкалы (суммы базовых).",
        "Пункты 2, 4, 5, 6 — обратные.",
    ],
}


# Ключи, которые в источнике заданы, но не могут считаться автоматически:
# ответ требует развёрнутого обоснования (M15 — тест критического мышления).
# Ключ перенесён из источника дословно; в системе ответ сохраняется текстом,
# а баллы проставляет психолог.
MANUAL_KEYS: Dict[int, Dict[str, object]] = {
    15: {
        "rule": "Максимальная сумма — 46 баллов: 1 балл за правильный ответ, "
                "2 балла — за правильное обоснование. Оценивает психолог.",
        "rows": [
            (1, "а) Нет",
             "б) Если в тёмном, но сухом подвале листья тоже будут белыми, а в "
             "сыром, но светлом — зелёными; в) в задаче указаны две причины "
             "(темнота и сырость), а в выводе учтена только одна",
             "1 / 2 / 1 (макс. 4)"),
            (2, "а) Да",
             "в) Не все писатели — переводчики, есть и не переводчики, и не "
             "владеющие иностранным языком (п. б баллов не даёт)",
             "1 / 2 (макс. 3)"),
            (3, "а) Нет",
             "б) Некоторые деревья могут иметь, а могут не иметь красивые "
             "цветы, потому что деревья могут быть и не садовыми",
             "1 / 2 (макс. 3)"),
            (4, "а) Нет",
             "б) В обоих утверждениях говорится про некоторые объекты, значит, "
             "вывод неопределённый: зайцы могут быть в лесу (и не только), а "
             "могут и не быть",
             "1 / 2 (макс. 3)"),
            (5, "а) Самый светлый — Вова; б) Самый старший — Коля; "
                "в) Выше всех — Сергей",
             "а.1) Если Коля темнее Сергея, значит Сергей светлее Коли, а Вова "
             "ещё светлее; б.1) Сергей младше Вовы, а Коля старше Вовы; "
             "в.1) Вова ниже Коли, а Сергей выше Коли",
             "1/2 × 3 (макс. 9)"),
            (6, "Волков — первое место, Борисов и Григорьев — второе",
             "Волков занял место, отличное от Борисова и Григорьева, значит, "
             "Борисов и Григорьев заняли одинаковое место — второе",
             "2 (макс. 2)"),
            (7, "а) От усиленного питания (при условии отсутствия движения); "
                "б) От движения (при условии отсутствия усиленного питания); "
                "в) От обоих вместе (при условии, что по отдельности ни одно "
                "не помогало)",
             "—",
             "1 × 3 (макс. 3)"),
            (8, "Много разговаривали с соседями",
             "Это характеристика, общая у всех троих",
             "1 (макс. 1)"),
            (9, "а) «Воет вьюга»; б) медведь ловит рыбу в промоине",
             "«Воет вьюга» не относится к основной теме; основная тема — "
             "медведь ловит рыбу в промоине",
             "1 / 2 (макс. 3)"),
            (10, "а) «Чайки тоже съедают рыбу на берегу»; б) «Пеликаны»",
             "Первое предложение не относится к основной теме текста",
             "1 / 2 (макс. 3)"),
            (11, "а) Да; б) «А кругом стоит тишина»",
             "Последнее предложение противоположно по значению другим "
             "(дятел ударяет клювом — громкий стук)",
             "1 / 2 (макс. 3)"),
            (12, "а) «Дул тихий ветерок»; б) «гнездышко»",
             "Предложение про ветерок не относится к основной теме текста",
             "1 / 2 (макс. 3)"),
            (13, "Нужно попросить пояснить неизвестные выражения или попросить "
                 "сделать это того, кто выдвинул тезис",
             "Термины: экстраверт — общительный человек, непотизм — "
             "покровительство родственникам, феспианка — поклонница "
             "драматического искусства, целибат — безбрачие",
             "2 (макс. 2)"),
            (14, "а) Неясно, что считать «несовместимым с человеческим "
                 "достоинством» и как понимать термины «жестокий», "
                 "«бесчеловечный»",
             "б) Определить это не легче, чем решить, являются ли меры "
             "жестокими",
             "1 / 2 (макс. 3)"),
            (15, "Водителя зовут так же, как и тебя",
             "Поскольку задача начинается со слов «Предположим, ты являешься "
             "водителем автобуса»; вся остальная информация нерелевантна",
             "1 (макс. 1)"),
        ],
        "categories": [
            ("1", "2–4",
             "Умение делать логические умозаключения и обосновывать ответ"),
            ("2", "5–6",
             "Умение оценивать последовательности умозаключений"),
            ("3", "1, 7, 8",
             "Умение анализировать и делать заключение о причинах явлений"),
            ("4", "9–12",
             "Умение анализировать и оценивать содержание текстов "
             "(обнаруживать ошибки)"),
            ("5", "13–14",
             "Умение обнаруживать ошибки, связанные с неопределённостью "
             "и двусмысленностью терминов"),
            ("6", "15",
             "Умение находить релевантную информацию на фоне избыточной"),
        ],
        "category_rule": "Каждая категория оценивается как сформированная "
                         "(правильный ответ + обоснование), частично "
                         "сформированная (правильный ответ без обоснования) "
                         "или несформированная (нет ни ответа, ни обоснования).",
    },
}


# Разбивка ключа M15 на оцениваемые компоненты: задание -> ((критерий, максимум), ...).
# Используется формой ручной оценки в веб-интерфейсе; сумма максимумов — 46 баллов.
MANUAL_CRITERIA: Dict[int, Tuple[Tuple[str, int], ...]] = {
    1: (("а) ответ «Нет»", 1),
        ("б) условие проверки", 2),
        ("в) пояснение", 1)),
    2: (("а) ответ «Да»", 1), ("в) обоснование", 2)),
    3: (("а) ответ «Нет»", 1), ("б) обоснование", 2)),
    4: (("а) ответ «Нет»", 1), ("б) обоснование", 2)),
    5: (("а) Вова", 1), ("а.1) обоснование", 2),
        ("б) Коля", 1), ("б.1) обоснование", 2),
        ("в) Сергей", 1), ("в.1) обоснование", 2)),
    6: (("ответ и обоснование", 2),),
    7: (("а) питание", 1), ("б) движение", 1), ("в) вместе", 1)),
    8: (("общая причина", 1),),
    9: (("а) «Воет вьюга»", 1), ("б) основная тема", 2)),
    10: (("а) лишнее предложение", 1), ("б) «Пеликаны»", 2)),
    11: (("а) Да", 1), ("б) «А кругом стоит тишина»", 2)),
    12: (("а) «Дул тихий ветерок»", 1), ("б) «гнездышко»", 2)),
    13: (("ответ", 2),),
    14: (("а) что неясно", 1), ("б) обоснование", 2)),
    15: (("ответ", 1),),
}


def _spectrum_of(mid: int) -> Tuple[int, str]:
    for sid, name, mids in SPECTRA_CONFIG:
        if mid in mids:
            return sid, name
    return 0, "?"


def _answer_score(question: Question, raw: str) -> int:
    """Балл ответа по правилам движка (с учётом разворота обратных пунктов)."""
    score = question.scoring_map.get(raw, 0)
    if question.direction == QuestionDirection.REVERSE:
        values = list(question.scoring_map.values())
        if values:
            score = (max(values) + min(values)) - score
    return score


def _scenario_answers(block, mid: int, mode: str) -> List[Answer]:
    """Ответы по всем вопросам методики по одному из сценариев.

    mode: "first" — первый допустимый вариант, "min" — вариант с минимальным
    итоговым баллом, "max" — с максимальным.
    """
    answers: List[Answer] = []
    for q in block.get_questions(mid):
        keys = block.get_answer_keys(mid, q.id)
        if not keys:
            continue
        if mode == "first":
            raw = keys[0]
        else:
            scored = [( _answer_score(q, k), k) for k in keys]
            scored.sort(key=lambda p: p[0])
            raw = scored[0][1] if mode == "min" else scored[-1][1]
        answers.append(Answer(
            question_id=q.id,
            raw_value=raw,
            score=_answer_score(q, raw),
            is_valid=True,
            is_skipped=False,
        ))
    return answers


def _expected_raws(mid: int) -> Dict[int, List[str]]:
    """Ожидаемые ответы по ключу: пункт → список правильных вариантов."""
    out: Dict[int, List[str]] = {}
    for item, per_scale in MATCH_KEYS.get(mid, {}).items():
        for raw in per_scale.values():
            if raw not in out.setdefault(item, []):
                out[item].append(raw)
    return out


def _key_scenario_answers(block, mid: int, mode: str) -> List[Answer]:
    """Ответы по ключу (mode="key") и вразрез с ключом (mode="anti").

    Для методик, где балл даёт совпадение с ключом (M1, M4, M9, M14),
    «минимум/максимум» бессмысленны: осмысленны «по ключу» и «против ключа».
    """
    expected = _expected_raws(mid)
    answers: List[Answer] = []
    for q in block.get_questions(mid):
        keys = block.get_answer_keys(mid, q.id)
        if not keys:
            continue
        good = [k for k in keys if k in expected.get(q.local_index, [])]
        bad = [k for k in keys if k not in expected.get(q.local_index, [])]
        if mode == "key":
            raw = good[0] if good else keys[0]
        else:
            raw = bad[0] if bad else keys[-1]
        answers.append(Answer(
            question_id=q.id,
            raw_value=raw,
            score=_answer_score(q, raw),
            is_valid=True,
            is_skipped=False,
        ))
    return answers


def _fmt(scale) -> str:
    return f"{scale.raw_score}/{scale.max_possible_score} — {scale.interpretation}"


def _scale_names(mid: int) -> Dict[int, str]:
    """Названия шкал методики, включая производные."""
    names = {s["scale_id"]: s["name"] for s in SCALES.get(mid, [])}
    for d in DERIVED.get(mid, []):
        names.setdefault(d["scale_id"], d["name"])
    return names


def _short_formula(mid: int) -> str:
    """Краткая формула обработки для сводной таблицы."""
    if not SCALES.get(mid):
        if mid in MANUAL_KEYS:
            return ("ручная оценка психологом по ключу: 1 балл за правильный "
                    "ответ + 2 балла за правильное обоснование; "
                    "максимум 46 баллов")
        return ("автоматического подсчёта нет: ответы текстовые, результат — "
                "после разметки психологом")
    kind = _default_kind(mid)
    if kind in ("match", "multi_match"):
        text = ("1 балл за каждый пункт, ответ которого совпал с ключом; "
                "балл шкалы — сумма совпадений")
    elif kind == "mean":
        text = ("балл шкалы — среднее арифметическое баллов её пунктов "
                "(округление до 2 знаков)")
    else:
        text = "балл пункта — по таблице ответов; балл шкалы — сумма баллов пунктов"
    derived = [d for d in DERIVED.get(mid, [])
               if d["scale_id"] not in {s["scale_id"] for s in SCALES.get(mid, [])}]
    if derived:
        names = _scale_names(mid)
        parts = []
        for d in derived:
            left = " + ".join(f"S{i}" for i in d.get("left", []))
            right = " + ".join(f"S{i}" for i in d.get("right", []))
            expr = f"S{d['scale_id']} ({names.get(d['scale_id'], '?')}) = {left}"
            if right:
                expr += f" {d.get('op', '+')} {right}"
            parts.append(expr)
        text += "; производные: " + "; ".join(parts)
    return text


def _keys_section(block, mid: int) -> List[str]:
    """Раздел «Ключи и формула подсчёта» (ТЗ, этап 2: ключи к методике).

    Для методик со совпадением с ключом приводится таблица «пункт → ключ →
    шкала»; для суммарных — таблица «пункт → баллы за варианты ответа».
    """
    lines: List[str] = ["**Ключи и формула подсчёта:**", ""]
    kind = _default_kind(mid)
    questions = block.get_questions(mid)
    names = _scale_names(mid)

    has_scoring = any(q.scoring_map for q in questions)
    if not SCALES.get(mid) and not has_scoring:
        if mid in MANUAL_KEYS:
            manual = MANUAL_KEYS[mid]
            lines.append("Ключ и формула подсчёта (оценка психологом):")
            lines.append("")
            lines.append(f"Правило: {manual['rule']}")
            lines.append("")
            lines.append("| Задание | Правильный ответ | Обоснование | Баллы |")
            lines.append("|---|---|---|---|")
            for no, answer, reason, points in manual["rows"]:
                lines.append(f"| {no} | {answer} | {reason} | {points} |")
            lines.append("")
            lines.append("Проверяемые категории умений:")
            lines.append("")
            lines.append("| Категория | Задания | Что проверяет |")
            lines.append("|---|---|---|")
            for num, tasks, what in manual["categories"]:
                lines.append(f"| {num} | {tasks} | {what} |")
            lines.append("")
            lines.append(f"Оценка категории: {manual['category_rule']}")
            lines.append("")
            lines.append("Система сохраняет ответы дословно; автоматического "
                         "подсчёта нет, потому что обоснование оценивает "
                         "психолог.")
            lines.append("")
            return lines
        lines.append("Ключей и автоматического подсчёта нет: методика с "
                     "текстовыми ответами. Ответы сохраняются дословно, баллы "
                     "и шкалы появляются после разметки психологом.")
        lines.append("")
        return lines

    if kind in ("match", "multi_match"):
        keys = MATCH_KEYS.get(mid, {})
        lines.append("Правило: 1 балл по шкале за каждый пункт, ответ на который "
                     "совпал с её ключом; любой другой ответ даёт 0 баллов.")
        lines.append("")
        lines.append("| Пункт | Ключ (ответ, дающий 1 балл) | Шкала |")
        lines.append("|---|---|---|")
        for q in questions:
            per_scale = keys.get(q.local_index, {})
            if not per_scale:
                lines.append(f"| {q.local_index} | — (пункт не входит в ключи) | — |")
                continue
            for sid, raw in sorted(per_scale.items()):
                lines.append(f"| {q.local_index} | «{raw}» | {sid}. {names.get(sid, '?')} |")
        lines.append("")
        if mid == 1:
            lines.append("Ответ «0» (не знаю) не совпадает ни с одним ключом и "
                         "балла не даёт.")
        elif mid == 14:
            lines.append("Буква однозначно задаёт стиль: А — «Действие», "
                         "Б — «Люди», В — «Процесс», Г — «Идеи»; в каждой паре "
                         "допустимы только две буквы из четырёх.")
        else:
            lines.append("Пункт может входить сразу в несколько шкал — тогда один "
                         "и тот же ответ даёт по 1 баллу каждой из них.")
        lines.append("")
        return lines

    lines.append("Балл пункта берётся из таблицы ниже; балл шкалы — "
                 + ("среднее арифметическое баллов её пунктов (2 знака)."
                    if kind == "mean"
                    else "сумма баллов её пунктов."))
    lines.append("")
    lines.append("| Пункт | Баллы за варианты ответа | Направление |")
    lines.append("|---|---|---|")
    for q in questions:
        opts = "; ".join(f"{k} → {v}" for k, v in q.scoring_map.items())
        direction = ("обратный" if q.direction == QuestionDirection.REVERSE
                     else "прямой")
        lines.append(f"| {q.local_index} | {opts} | {direction} |")
    lines.append("")

    rev_ranges = sorted({
        (min(q.scoring_map.values()), max(q.scoring_map.values()))
        for q in questions
        if q.direction == QuestionDirection.REVERSE and q.scoring_map
    })
    if rev_ranges:
        formulas = "; ".join(f"({hi} + {lo}) − балл = {hi + lo} − балл"
                             for lo, hi in rev_ranges)
        lines.append("Обратные пункты разворачиваются один раз, в движке: "
                     "итоговый балл = (максимум + минимум) − балл пункта, "
                     f"то есть {formulas}.")
        lines.append("")

    derived = [d for d in DERIVED.get(mid, [])
               if d["scale_id"] not in {s["scale_id"] for s in SCALES.get(mid, [])}]
    if derived:
        lines.append("| Производная шкала | Формула |")
        lines.append("|---|---|")
        for d in derived:
            left = " + ".join(f"S{i}" for i in d.get("left", []))
            right = " + ".join(f"S{i}" for i in d.get("right", []))
            expr = left + (f" {d.get('op', '+')} {right}" if right else "")
            lines.append(f"| {d['scale_id']}. {names.get(d['scale_id'], '?')} "
                         f"| {expr} |")
        lines.append("")
    return lines


def _kind_text(mid: int) -> str:
    if not SCALES.get(mid):
        if mid in MANUAL_KEYS:
            return ("ручная оценка по ключу психологом: 1 балл за правильный "
                    "ответ, 2 балла за правильное обоснование "
                    "(автоподсчёта нет)")
        return ("автоматического подсчёта нет: ответы текстовые, сохраняются "
                "дословно")
    base = _default_kind(mid)
    known = {s["scale_id"] for s in SCALES.get(mid, [])}
    derived = [d for d in DERIVED.get(mid, []) if d["scale_id"] not in known]
    if base == "match":
        text = "совпадение с ключом: 1 балл за ответ, совпавший с ключом"
    elif base == "multi_match":
        text = "по 1 баллу за пункт, ответ которого совпал с ключом этой шкалы"
    elif base == "mean":
        text = "среднее арифметическое по пунктам шкалы"
    else:
        text = "сумма баллов по пунктам шкалы"
    if derived:
        text += "; дополнительно производные шкалы (суммы/разности базовых)"
    return text


def _format_hint(mid: int) -> str:
    hint = ANSWER_SPECS[mid].short_hint or "свободный текст"
    if mid == 14:
        hint += " (в каждой паре — свои две буквы)"
    return hint


def _scale_table(mid: int) -> List[str]:
    lines = [
        "| Шкала | Пункты | Максимум | Диапазоны |",
        "|---|---|---|---|",
    ]
    for s in SCALES.get(mid, []):
        items = s["items"]
        shown = (", ".join(str(i) for i in items[:12])
                 + (f" … (всего {len(items)})" if len(items) > 12 else ""))
        bands = "; ".join(f"до {int(sh * 100)}% — {txt}" for sh, txt in s.get("bands", []))
        lines.append(f"| {s['scale_id']}. {s['name']} | {shown} | {s['max_score']} | {bands} |")
    for d in DERIVED.get(mid, []):
        if d["scale_id"] in {s["scale_id"] for s in SCALES.get(mid, [])}:
            continue
        left = ", ".join(str(i) for i in d.get("left", []))
        right = ", ".join(str(i) for i in d.get("right", []))
        lines.append(
            f"| {d['scale_id']}. {d['name']} (производная) | "
            f"{d.get('op', '+')} шкалы {left} и {right} | {d['max_score']} | — |")
    return lines


def build_methodology_docs() -> str:
    """Собирает markdown-документацию по всем 20 методикам."""
    blocks = create_all_blocks()
    out: List[str] = []
    out.append("# Этап 2: документация по методикам")
    out.append("")
    out.append("Документ сгенерирован из кода: "
               "`python -m survey_engine.methodology_blocks.methodology_docs`.")
    out.append("Примеры в колонках — фактический вывод подсчёта для "
               "одинакового ответа на все вопросы методики.")
    out.append("")
    out.append("Обозначения сценариев:")
    out.append("")
    out.append("- **«первый вариант»** — на каждый вопрос выбран первый "
               "допустимый вариант ответа;")
    out.append("- **«все минимум» / «все максимум»** — на каждый вопрос выбран "
               "вариант с минимальным / максимальным итоговым баллом "
               "(для методик, где балл считается суммой);")
    out.append("- **«по ключу» / «против ключа»** — на каждый вопрос выбран "
               "ответ, совпадающий с ключом / не совпадающий с ним "
               "(для методик, где балл даёт совпадение с ключом).")
    out.append("")

    out.append("## Сводка: формулы обработки ответов")
    out.append("")
    out.append("| Методика | Формула |")
    out.append("|---|---|")
    for block in blocks:
        for mid in block.get_methodology_ids():
            out.append(f"| {mid}. {METHOD_NAMES[mid]} | {_short_formula(mid)} |")
    out.append("")

    for block in blocks:
        for mid in block.get_methodology_ids():
            sid, sname = _spectrum_of(mid)
            questions = block.get_questions(mid)
            spec = ANSWER_SPECS[mid]
            out.append(f"## Методика {mid}. {METHOD_NAMES[mid]}")
            out.append("")
            out.append(f"- **Спектр**: {sid}. {sname}")
            out.append(f"- **Пунктов**: {len(questions)}")
            out.append(f"- **Формат ответа**: {_format_hint(mid)}")
            out.append(f"- **Правило подсчёта**: {_kind_text(mid)}")
            if mid in REVERSE and REVERSE[mid]:
                out.append(f"- **Обратные пункты**: "
                           f"{', '.join(str(i) for i in REVERSE[mid])}")
            out.append("")

            instruction = INSTRUCTIONS.get(mid, "")
            if instruction:
                if mid in AUTHORED_INSTRUCTIONS:
                    out.append("**Инструкция (составлена нашей командой — "
                               "в источнике текста нет):**")
                else:
                    out.append("**Инструкция (из источника):**")
                out.append("")
                out.append("> " + instruction.replace("\n", "\n> "))
            else:
                out.append("**Инструкция:** в источнике текстовой инструкции "
                           "нет — движок показывает общую инструкцию спектра.")
            out.append("")

            out.append("**Шкалы:**")
            out.append("")
            if SCALES.get(mid) or DERIVED.get(mid):
                out.extend(_scale_table(mid))
            elif mid in MANUAL_KEYS:
                out.append("Шкал нет: методика с текстовыми ответами, "
                           "автоматического подсчёта не предусмотрено; итоговый "
                           "балл — ручная оценка 15 заданий (максимум 46).")
            else:
                out.append("Шкал нет: методика с текстовыми ответами, "
                           "автоматического подсчёта не предусмотрено.")
            out.append("")

            out.extend(_keys_section(block, mid))

            if spec.options:
                if _default_kind(mid) in ("match", "multi_match"):
                    names = ("первый вариант", "по ключу", "против ключа")
                    scen = {
                        "первый вариант": _scenario_answers(block, mid, "first"),
                        "по ключу": _key_scenario_answers(block, mid, "key"),
                        "против ключа": _key_scenario_answers(block, mid, "anti"),
                    }
                else:
                    names = ("первый вариант", "все минимум", "все максимум")
                    scen = {
                        "первый вариант": _scenario_answers(block, mid, "first"),
                        "все минимум": _scenario_answers(block, mid, "min"),
                        "все максимум": _scenario_answers(block, mid, "max"),
                    }
                results = {name: block.calculate_scores(mid, ans)
                           for name, ans in scen.items()}
                out.append("**Примеры: «ответил так-то → результат такой-то»**")
                out.append("")
                out.append("| Шкала | " + " | ".join(f"«{n}»" for n in names) + " |")
                out.append("|---|---|" + "---|" * (len(names) - 1))
                base = results[names[0]]
                for idx, scale in enumerate(base):
                    cells = []
                    for name in names:
                        variants = results[name]
                        if idx < len(variants):
                            cells.append(_fmt(variants[idx]))
                        else:
                            cells.append("—")
                    out.append(f"| {scale.scale_name} | " + " | ".join(cells) + " |")
                out.append("")
                out.append("Текстовые выводы по этим же сценариям (пример для "
                           "первой шкалы):")
                out.append("")
                for name in (names[0], names[-1]):
                    variants = results[name]
                    if variants:
                        out.append(f"- «{name}»: {variants[0].conclusion}")
                out.append("")
                out.append("Варианты формулировки вывода для первого сценария "
                           "(задание этапа 2: «несколько вариантов текстовых "
                           "выводов для разных уровней»):")
                out.append("")
                first = results[names[0]][0] if results[names[0]] else None
                if first:
                    for i, variant in enumerate(first.conclusion_variants, 1):
                        out.append(f"{i}. {variant}")
                out.append("")
            else:
                out.append("**Примеры:** методика с текстовыми ответами, "
                           "автоподсчёта нет — результат появляется после "
                           "разметки психологом.")
                if mid in MANUAL_KEYS:
                    out.append("")
                    out.append("Пример ручной оценки по ключу:")
                    out.append("")
                    out.append("- задание 1: респондент ответил «Нет» (п. а), "
                               "указал условие проверки (п. б) и пояснил его "
                               "(п. в) → 1 + 2 + 1 = **4 балла**;")
                    out.append("- задание 5: три подзадачи, по каждой верный "
                               "ответ с обоснованием → 1/2 × 3 = **9 баллов**;")
                    out.append("- задание 8: верна общая причина, обоснование "
                               "не требуется → **1 балл**;")
                    out.append("- максимум по всем 15 заданиям — **46 баллов**.")
                out.append("")

            notes = NOTES.get(mid, [])
            if notes:
                out.append("**Ограничения и допущения:**")
                out.append("")
                for note in notes:
                    out.append(f"- {note}")
                out.append("")

    return "\n".join(out)


if __name__ == "__main__":
    import io
    import os

    target = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
        "docs", "ДОКУМЕНТАЦИЯ_ЭТАП2_МЕТОДИКИ.md",
    )
    text = build_methodology_docs()
    with io.open(target, "w", encoding="utf-8") as f:
        f.write(text)
    print(f"Записан {target} ({len(text)} символов)")
