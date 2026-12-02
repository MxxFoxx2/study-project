"""Фабрика блоков Этапа 2: сборка 9 спектров из 20 методик."""

from functools import lru_cache
from typing import List, Dict, Optional
from .spec import MethodologySpec, ScaleSpec
from .blocks import MethodologyBlock
from .instructions import INSTRUCTIONS
from ..interfaces import IThematicBlock


# Конфигурация спектров (Этап 1)
SPECTRA_CONFIG = [
    (1, "Морально-этическая сфера", [1, 2]),
    (2, "Информационно-когнитивная сфера", [3, 4]),
    (3, "Когнитивные стили", [5]),
    (4, "Стратегии совладания", [6]),
    (5, "Альтруистические установки", [7]),
    (6, "Метакогнитивная осведомлённость", [8]),
    (7, "Самоотношение и поведение", [9, 10]),
    (8, "Личностные и мотивационные свойства", [11, 12, 13, 14, 15]),
    (9, "Темперамент и свойства личности", [16, 17, 18, 19, 20]),
]


# Официальные наименования методик из `Материалы/Задания по УП.01.01_ ПМ.01.pdf`
# (лист «Примечание: ниже приведены методики»). Используются в отчётах и
# «Портрете личности», во время опроса не показываются (ТЗ: без названий
# методик и без авторов).
METHOD_NAMES = {
    1: "Оценка особенностей личности",
    2: "Индекс устойчивости идентичности",
    3: "Критическое мышление",
    4: "Когнитивная рефлексия",
    5: "Когнитивные стили",
    6: "Методика СОРЕ",
    7: "Методика измерения альтруистических установок",
    8: "Метакогнитивная включенность в деятельность",
    9: "Методика СО",
    10: "Методика СПД",
    11: "ПОАК",
    12: "Мотивация учебной деятельности",
    13: "СЖО",
    14: "Стили коммуникации",
    15: "Тест-опросник критического мышления (КМ)",
    16: "Потребность в познании",
    17: "Формально-динамические свойства индивидуальности (темперамент)",
    18: "Фундаментальные свойства личности",
    19: "Черты характера",
    20: "Эмоциональный интеллект",
}


# Способ подсчёта шкал. В словарях `scales.py` поля "kind" нет, поэтому
# он определяется по методике: 1 — совпадение с ключом, 4/9/14 — по одному
# баллу за пункт в конкретную шкалу, 12 — среднее арифметическое.
MATCH_KIND = {1: "match", 4: "multi_match", 9: "multi_match", 14: "multi_match"}
MEAN_KIND = {12}


def _default_kind(mid: int) -> str:
    if mid in MEAN_KIND:
        return "mean"
    return MATCH_KIND.get(mid, "sum")


def _make_methodology_spec(mid: int, scales_data: List[Dict], match_keys: Dict, multi_keys: Dict, reverse_items: List[int], derived_scales: List[Dict]) -> MethodologySpec:
    from .spec import AnswerSpec, ScaleSpec
    from .spec import ANSWER_SPECS

    default_kind = _default_kind(mid)
    scales = []
    for s in scales_data:
        scales.append(ScaleSpec(
            scale_id=s["scale_id"],
            name=s["name"],
            items=s["items"],
            max_score=s["max_score"],
            bands=tuple(s.get("bands", [])),
            kind=s.get("kind", default_kind),
            formula_left=s.get("formula_left"),
            formula_op=s.get("formula_op", "+"),
            formula_right=s.get("formula_right"),
            min_score=s.get("min_score", 0),
        ))

    # Производные шкалы, которых нет среди базовых (M17 «ИОАД», M20 «ВЭИ/МЭИ/ОЭИ»).
    existing = {s.scale_id for s in scales}
    for d in derived_scales:
        if d["scale_id"] in existing:
            continue
        scales.append(ScaleSpec(
            scale_id=d["scale_id"],
            name=d["name"],
            items=[],
            max_score=d["max_score"],
            bands=(),
            kind="derived",
            formula_left=d.get("left", []),
            formula_op=d.get("op", "+"),
            formula_right=d.get("right", []),
            min_score=d.get("min_score", 0),
        ))

    return MethodologySpec(
        id=mid,
        name=METHOD_NAMES[mid],
        spectrum_id=next(sid for sid, _, mids in SPECTRA_CONFIG if mid in mids),
        answer_spec=ANSWER_SPECS[mid],
        reverse_items=reverse_items,
        scales=scales,
        match_keys=match_keys.get(mid, {}),
        multi_keys=multi_keys.get(mid, {}),
        instruction=INSTRUCTIONS.get(mid, ""),
    )


def create_spectrum_block(spectrum_id: int) -> IThematicBlock:
    """Создаёт блок для одного спектра (1..9)."""
    from . import SCALES, REVERSE, MATCH_KEYS, MULTI_KEYS, DERIVED

    config = next((sid, name, mids) for sid, name, mids in SPECTRA_CONFIG if sid == spectrum_id)
    sid, name, mids = config

    method_specs = []
    for mid in mids:
        spec = _make_methodology_spec(
            mid,
            scales_data=SCALES.get(mid, []),
            match_keys=MATCH_KEYS,
            multi_keys=MULTI_KEYS,
            reverse_items=REVERSE.get(mid, []),
            derived_scales=DERIVED.get(mid, []),
        )
        method_specs.append(spec)

    return MethodologyBlock(sid, name, method_specs)


def create_all_blocks() -> List[IThematicBlock]:
    return [create_spectrum_block(sid) for sid, _, _ in SPECTRA_CONFIG]


@lru_cache(maxsize=None)
def methodology_spec(methodology_id: int) -> MethodologySpec:
    """Спецификация одной методики (нужна для подсчёта вклада ответа)."""
    from . import DERIVED, MATCH_KEYS, MULTI_KEYS, REVERSE, SCALES

    return _make_methodology_spec(
        methodology_id,
        scales_data=SCALES.get(methodology_id, []),
        match_keys=MATCH_KEYS,
        multi_keys=MULTI_KEYS,
        reverse_items=REVERSE.get(methodology_id, []),
        derived_scales=DERIVED.get(methodology_id, []),
    )


def match_score(methodology_id: int, question_id: int, raw_answer: str,
                direct_score: int = 0) -> int:
    """Балл ответа с учётом ключей совпадения (M1, M4, M9, M14).

    У этих методик варианты ответа сами по себе стоят 0 баллов: балл
    начисляется, только если ответ совпал с ключом конкретной шкалы.
    Возвращаем число шкал, получивших 1 балл за этот ответ, плюс прямой
    балл (для методик со смешанными шкалами).
    """
    spec = methodology_spec(methodology_id)
    keyed = [s for s in spec.scales if s.kind in ("match", "multi_match")]
    if not keyed:
        return direct_score
    index = question_id % 1000
    matches = 0
    for scale in keyed:
        keys = spec.match_keys if scale.kind == "match" else spec.multi_keys
        expected = (keys or {}).get(index, {}).get(scale.scale_id)
        if expected is not None and raw_answer == expected:
            matches += 1
    return direct_score + matches


def validate_keys(blocks: Optional[List[IThematicBlock]] = None) -> List[str]:
    """Проверка согласованности ключей со шкалами и вариантами ответов.

    ТЗ, этап 2: «обработка ошибок … ошибка в ключах». Проверка ловит:
    ключ для несуществующего пункта; ключ для шкалы, в которую пункт не
    входит; ключ, которого нет среди допустимых ответов пункта; пункт
    match/multi_match-шкалы, для которого ключ не задан.

    Возвращает список человекочитаемых проблем; пустой список — ключи
    согласованы. Функция не бросает исключений: опрос можно продолжать,
    но о проблемах нужно сообщить.
    """
    from . import MATCH_KEYS

    blocks = create_all_blocks() if blocks is None else blocks
    by_mid = {}
    for block in blocks:
        for mid in block.get_methodology_ids():
            by_mid[mid] = block

    problems: List[str] = []
    for mid in sorted(MATCH_KEYS):
        block = by_mid.get(mid)
        if block is None:
            problems.append(f"M{mid}: ключи заданы, но методика не загружена")
            continue
        keys = MATCH_KEYS[mid]
        for idx in sorted(keys):
            question = block.get_question(mid, idx)
            if question is None:
                problems.append(
                    f"M{mid}: ключ для пункта {idx}, которого нет в тексте методики")
                continue
            allowed = block.get_answer_keys(mid, question.id)
            for sid, raw in sorted(keys[idx].items()):
                if sid not in question.scale_ids:
                    problems.append(
                        f"M{mid} п.{idx}: ключ для шкалы S{sid}, "
                        f"но пункт в неё не входит")
                if raw not in allowed:
                    problems.append(
                        f"M{mid} п.{idx} S{sid}: ключ «{raw}» не входит "
                        f"в допустимые ответы ({', '.join(allowed)})")

        if _default_kind(mid) in ("match", "multi_match"):
            for question in block.get_questions(mid):
                for sid in question.scale_ids:
                    if keys.get(question.local_index, {}).get(sid) is None:
                        problems.append(
                            f"M{mid} п.{question.local_index} S{sid}: "
                            f"нет ключа для шкалы")
    return problems
