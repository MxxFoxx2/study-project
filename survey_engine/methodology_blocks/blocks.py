"""Реализация IThematicBlock для Этапа 2 — 20 методик."""

import re
from typing import Dict, List, Optional, Tuple

from ..contracts import (
    Answer, Question, ScaleResult, AnswerType, QuestionDirection
)
from ..interfaces import IThematicBlock
from .spec import (
    AnswerSpec, ScaleSpec, MethodologySpec, ANSWER_SPECS, AnswerOption
)
from .items import TEXTS


# ---------- Утилиты подсчёта ----------

def _build_scoring_map(spec: AnswerSpec, reverse: bool) -> Dict[str, int]:
    """Готовит scoring_map для Question по прямым баллам.

    Обратные ключи здесь НЕ разворачиваются: `Question.direction = REVERSE`,
    а разворот выполняет движок (`SurveyEngine._compute_score`) по формуле
    `(max + min) - прямой_балл`. Двойной разворот (и в блоке, и в движке)
    обнулял обратные ключи.
    """
    return {opt.key: opt.points for opt in spec.options}


# mapping from methodology_id to AnswerType
_METHOD_ANSWER_TYPE = {
    1: AnswerType.YES_NO_DONT_KNOW,      # M1: +/-
    2: AnswerType.LIKERT_5,              # M2: 1..5
    3: AnswerType.LIKERT_4_QUALITY,      # M3: 1..4 quality
    4: AnswerType.MULTIPLE_CHOICE_4,     # M4: a/b/c/d
    5: AnswerType.LIKERT_5,              # M5: 1..5
    6: AnswerType.LIKERT_4_FREQUENCY,    # M6: frequency 1..4
    7: AnswerType.LIKERT_7,              # M7: -3..3 (7 points)
    8: AnswerType.LIKERT_5,              # M8: 1..5 agree
    9: AnswerType.YES_NO_DONT_KNOW,      # M9: +/- (yes/no)
    10: AnswerType.YES_NO_DONT_KNOW,     # M10: да/иногда/нет
    11: AnswerType.LIKERT_4_FREQUENCY,   # M11: 0..4 frequency
    12: AnswerType.LIKERT_5,             # M12: 1..5 mean
    13: AnswerType.LIKERT_7,             # M13: 1..7 bipolar
    14: AnswerType.MULTIPLE_CHOICE_4,    # M14: letter choice
    15: AnswerType.LIKERT_5_META,        # M15: text
    16: AnswerType.LIKERT_7,             # M16: 1..7
    17: AnswerType.LIKERT_5,             # M17: 1..5
    18: AnswerType.LIKERT_5,             # M18: 1..5
    19: AnswerType.LIKERT_5,             # M19: 1..5
    20: AnswerType.LIKERT_5,             # M20: 1..4
}


# Синонимы ввода: то, что человек видит в списке вариантов, должно
# приниматься наравне с ключом («да (+)» → «+», «неверно» → «-»).
ANSWER_ALIASES: Dict[int, Dict[str, str]] = {
    1: {
        "да": "+", "yes": "+", "плюс": "+",
        "нет": "-", "no": "-", "минус": "-",
        "не знаю": "0", "незнаю": "0",
    },
    9: {
        "верно": "+", "да": "+", "yes": "+",
        "неверно": "-", "нет": "-", "no": "-",
    },
    10: {
        "+": "да", "-": "нет",
    },
}


def _answer_type(mid: int) -> AnswerType:
    return _METHOD_ANSWER_TYPE.get(mid, AnswerType.LIKERT_5)


def _per_item_option_keys(mid: int, text: str) -> Optional[List[str]]:
    """Ключи вариантов ответа, допустимые именно для этого пункта.

    M14 («Стили коммуникации»): в каждой паре утверждений стоят только две
    буквы из четырёх (А/Б/В/Г), и буква однозначно задаёт стиль —
    «Действие» / «Люди» / «Процесс» / «Идеи». Показывать и принимать все
    четыре буквы значит предлагать варианты, которых в паре нет.
    """
    if mid != 14:
        return None
    letters: List[str] = []
    for ch in re.findall(r"^([А-Г]):", text, re.M):
        if ch not in letters:
            letters.append(ch)
    return letters or None


class MethodologyBlock(IThematicBlock):
    """Один спектр методик (1–9), внутри — несколько методик."""

    def __init__(self, spectrum_id: int, spectrum_name: str, method_specs: List[MethodologySpec]):
        self._spectrum_id = spectrum_id
        self._spectrum_name = spectrum_name
        self._last_error = ""

        # быстрые доступы
        self._method_names: Dict[int, str] = {}
        self._questions: Dict[int, Dict[int, Question]] = {}
        self._specs: Dict[int, MethodologySpec] = {}
        # допустимые ключи ответа по пункту (M14: только буквы своей пары)
        self._allowed_keys: Dict[int, Dict[int, List[str]]] = {}

        for ms in method_specs:
            self._method_names[ms.id] = ms.name
            self._specs[ms.id] = ms
            self._questions[ms.id] = self._build_questions(ms)

    def _build_questions(self, ms: MethodologySpec) -> Dict[int, Question]:
        out = {}
        spec = ms.answer_spec
        for idx, text in TEXTS.get(ms.id, {}).items():
            rev = idx in (ms.reverse_items or [])
            per_item = _per_item_option_keys(ms.id, text)
            if per_item:
                self._allowed_keys.setdefault(ms.id, {})[idx] = per_item
                labels = [o.label for o in spec.options if o.key in per_item]
            else:
                labels = [o.label for o in spec.options]
            q = Question(
                id=ms.id * 1000 + idx,
                methodology_id=ms.id,
                spectrum_id=self._spectrum_id,
                local_index=idx,
                text=text,
                answer_type=_answer_type(ms.id),
                direction=QuestionDirection.REVERSE if rev else QuestionDirection.DIRECT,
                scoring_map=_build_scoring_map(spec, rev),
                options=labels if spec.options else [],
                scale_ids=[s.scale_id for s in ms.scales if idx in s.items],
            )
            out[idx] = q
        return out

    # ---------- IThematicBlock ----------

    def get_spectrum_id(self) -> int:
        return self._spectrum_id

    def get_spectrum_name(self) -> str:
        return self._spectrum_name

    def get_instruction(self, methodology_id: int) -> str:
        spec = self._specs.get(methodology_id)
        return spec.instruction if spec is not None else ""

    def get_methodology_name(self, methodology_id: int) -> str:
        """Официальное наименование методики (для отчётов, не для опроса)."""
        spec = self._specs.get(methodology_id)
        return spec.name if spec is not None else ""

    def get_methodology_ids(self) -> List[int]:
        return list(self._specs.keys())

    def get_questions(self, methodology_id: int) -> List[Question]:
        return [self._questions[methodology_id][i] for i in sorted(self._questions.get(methodology_id, {}))]

    def get_question(self, methodology_id: int, local_index: int) -> Optional[Question]:
        return self._questions.get(methodology_id, {}).get(local_index)

    def get_question_count(self, methodology_id: int) -> int:
        return len(self._questions.get(methodology_id, {}))

    def _resolve_key(self, methodology_id: int, idx: int, answer: str) -> Optional[str]:
        """Канонический ключ ответа либо None, если ответ недопустим.

        Учитывает синонимы (`ANSWER_ALIASES`): слово из списка вариантов
        («да», «неверно») принимается так же, как сам ключ («+», «-»).
        """
        spec = self._specs.get(methodology_id)
        if not spec:
            return None
        allowed = self._allowed_keys.get(methodology_id, {}).get(idx)
        if allowed is None:
            allowed = [o.key for o in spec.answer_spec.options]
        raw = answer.strip().lower()
        for key in allowed:
            if raw == key.lower():
                return key
        alias = ANSWER_ALIASES.get(methodology_id, {}).get(raw)
        if alias is not None and alias in allowed:
            return alias
        return None

    def validate_answer(self, methodology_id: int, question_id: int, answer: str) -> bool:
        idx = question_id % 1000
        spec = self._specs.get(methodology_id)
        if not spec:
            return False
        # M15: текстовые ответы, принимаем любой непустой текст
        if methodology_id == 15:
            return bool(answer.strip())
        return self._resolve_key(methodology_id, idx, answer) is not None

    def normalize_answer(self, methodology_id: int, question_id: int, answer: str) -> str:
        """Возвращает ответ в виде, в котором он записан в ключах.

        Интерфейс приводит ввод к нижнему регистру, а ключи M14 записаны
        заглавными буквами («А», «Б», «В», «Г»). Без нормализации валидный
        ответ не совпал бы с ключом и методика не набирала баллы.
        """
        idx = question_id % 1000
        if methodology_id == 15:
            return answer
        return self._resolve_key(methodology_id, idx, answer) or answer

    def get_answer_format_hint(self, methodology_id: int, question_id: int) -> str:
        idx = question_id % 1000
        spec = self._specs.get(methodology_id)
        if not spec:
            return ""
        allowed = self._allowed_keys.get(methodology_id, {}).get(idx)
        if allowed:
            return " / ".join(allowed)
        return spec.answer_spec.short_hint

    def get_answer_keys(self, methodology_id: int, question_id: int) -> List[str]:
        idx = question_id % 1000
        spec = self._specs.get(methodology_id)
        if not spec:
            return []
        allowed = self._allowed_keys.get(methodology_id, {}).get(idx)
        if allowed is None:
            allowed = [o.key for o in spec.answer_spec.options]
        return list(allowed)

    def get_last_error(self) -> str:
        return self._last_error

    def clear_error(self) -> None:
        self._last_error = ""

    # ---------- Подсчёт шкал ----------

    def calculate_scores(self, methodology_id: int, answers: List[Answer]) -> List[ScaleResult]:
        ms = self._specs.get(methodology_id)
        if not ms:
            self._set_error(f"Методика {methodology_id} не поддерживается")
            return []

        # answers по локальному индексу
        raw_by_idx: Dict[int, str] = {}
        score_by_idx: Dict[int, int] = {}
        for a in answers:
            if not a.is_valid or a.is_skipped:
                continue
            idx = a.question_id % 1000
            raw_by_idx[idx] = a.raw_value
            score_by_idx[idx] = a.score

        results: List[ScaleResult] = []
        # вспомогательные: базовые шкалы для derived
        base_scores: Dict[int, float] = {}

        for sc in ms.scales:
            if sc.kind == "sum":
                total = 0
                for idx in sc.items:
                    total += score_by_idx.get(idx, 0)
                base_scores[sc.scale_id] = total
                results.append(ScaleResult(
                    scale_id=sc.scale_id,
                    scale_name=sc.name,
                    methodology_id=methodology_id,
                    raw_score=total,
                    max_possible_score=sc.max_score,
                    interpretation=self._interpret_by_bands(total, sc),
                    conclusion=self._conclusion(total, sc),
                    conclusion_variants=self._conclusion_variants(total, sc),
                ))
            elif sc.kind == "mean":
                vals = [score_by_idx.get(idx, 0) for idx in sc.items if idx in score_by_idx]
                mean = round(sum(vals) / len(vals), 2) if vals else 0.0
                base_scores[sc.scale_id] = mean
                results.append(ScaleResult(
                    scale_id=sc.scale_id,
                    scale_name=sc.name,
                    methodology_id=methodology_id,
                    raw_score=mean,
                    max_possible_score=sc.max_score,
                    interpretation=self._interpret_by_bands(mean, sc),
                    conclusion=self._conclusion(mean, sc),
                    conclusion_variants=self._conclusion_variants(mean, sc),
                ))
            elif sc.kind == "match":
                # MATCH_KEYS: 1 балл если raw == expected
                total = 0
                mk = ms.match_keys or {}
                for idx in sc.items:
                    expected = mk.get(idx, {}).get(sc.scale_id)
                    if expected and raw_by_idx.get(idx) == expected:
                        total += 1
                base_scores[sc.scale_id] = total
                results.append(ScaleResult(
                    scale_id=sc.scale_id,
                    scale_name=sc.name,
                    methodology_id=methodology_id,
                    raw_score=total,
                    max_possible_score=sc.max_score,
                    interpretation=self._interpret_by_bands(total, sc),
                    conclusion=self._conclusion(total, sc),
                    conclusion_variants=self._conclusion_variants(total, sc),
                ))
            elif sc.kind == "multi_match":
                # MULTI_KEYS: per-item per-scale expected
                total = 0
                mk = ms.multi_keys or {}
                for idx in sc.items:
                    expected = mk.get(idx, {}).get(sc.scale_id)
                    if expected and raw_by_idx.get(idx) == expected:
                        total += 1
                base_scores[sc.scale_id] = total
                results.append(ScaleResult(
                    scale_id=sc.scale_id,
                    scale_name=sc.name,
                    methodology_id=methodology_id,
                    raw_score=total,
                    max_possible_score=sc.max_score,
                    interpretation=self._interpret_by_bands(total, sc),
                    conclusion=self._conclusion(total, sc),
                    conclusion_variants=self._conclusion_variants(total, sc),
                ))

        # derived (может зависеть от других derived — S5/S6 → S7 у M20,
        # поэтому результат сразу кладём в base_scores)
        for sc in ms.scales:
            if sc.kind == "derived":
                left_ids = sc.formula_left or []
                right_ids = sc.formula_right or []
                op = sc.formula_op
                left_sum = sum(base_scores.get(sid, 0) for sid in left_ids)
                right_sum = sum(base_scores.get(sid, 0) for sid in right_ids)
                val = left_sum + right_sum if op == "+" else left_sum - right_sum
                base_scores[sc.scale_id] = val
                results.append(ScaleResult(
                    scale_id=sc.scale_id,
                    scale_name=sc.name,
                    methodology_id=methodology_id,
                    raw_score=val,
                    max_possible_score=sc.max_score,
                    interpretation=f"Диапазон {sc.min_score}..{sc.max_score}: {val}",
                    conclusion=self._conclusion(val, sc),
                    conclusion_variants=self._conclusion_variants(val, sc),
                ))

        return results

    def _interpret_by_bands(self, raw: float, sc: ScaleSpec) -> str:
        if not sc.bands:
            return f"{raw} из {sc.max_score}"
        if sc.max_score <= 0:
            return str(raw)
        share = raw / sc.max_score
        for share_max, text in sc.bands:
            if share <= share_max:
                return text
        return sc.bands[-1][1]

    def _conclusion(self, raw: float, sc: ScaleSpec) -> str:
        """Развёрнутый текстовый вывод по шкале.

        Формулировка намеренно нейтральная: только балл, диапазон и уровень.
        Психологические рекомендации вправе добавить психолог на рабочей
        группе — это её содержательная часть, а не техническая.
        """
        return self._conclusion_variants(raw, sc)[0]

    @staticmethod
    def _fmt_num(value) -> str:
        """Число без лишних нулей: 12.0 → «12», 3.33 → «3.33»."""
        if isinstance(value, float) and value.is_integer():
            return str(int(value))
        return str(value)

    def _conclusion_variants(self, raw: float, sc: ScaleSpec) -> List[str]:
        """Несколько вариантов формулировки вывода для одного уровня.

        Задание практики, этап 2 («Разработчик (2)»): «Подготовить несколько
        вариантов текстовых выводов для разных уровней (низкий/средний/
        высокий)». Варианты отличаются формулировкой, не содержанием: балл,
        диапазон и уровень в них одни и те же. Основной вывод — первый,
        остальные доступны психологу для выбора.
        """
        val = self._fmt_num(raw)
        if sc.kind == "derived":
            return [
                f'По шкале «{sc.name}»: {val} (допустимый диапазон '
                f'{sc.min_score}..{sc.max_score}).',
                f'Шкала «{sc.name}»: {val} баллов; диапазон по методике — '
                f'{sc.min_score}..{sc.max_score}.',
                f'По шкале «{sc.name}» — {val}; допустимый диапазон по '
                f'методике: {sc.min_score}..{sc.max_score}.',
            ]
        level = self._interpret_by_bands(raw, sc)
        return [
            f'По шкале «{sc.name}»: {val} из {sc.max_score} — {level}.',
            f'Шкала «{sc.name}»: {val} баллов из {sc.max_score} ({level}).',
            f'По шкале «{sc.name}» получено {val} из {sc.max_score} баллов; '
            f'по шкале это {level}.',
        ]

    def interpret_scale(self, methodology_id: int, scale_id: int, raw_score: int) -> str:
        ms = self._specs.get(methodology_id)
        if not ms:
            return ""
        for sc in ms.scales:
            if sc.scale_id == scale_id:
                return self._interpret_by_bands(raw_score, sc)
        return ""

    def _set_error(self, err: str) -> None:
        self._last_error = err