# -*- coding: utf-8 -*-
"""Тестовые сценарии по каждой методике (Этап 2, роль «Тестировщик»).

Материалы требуют: «Составить набор тестовых сценариев для каждой методики:
все возможные комбинации ответов, граничные случаи, некорректные данные» и
«Проверить обработку ошибок: пропущенные вопросы, некорректные ответы».

Что проверяется для каждой из 20 методик:
- каждый вариант ответа каждого пункта (одиночный ответ);
- граничные сценарии: нет ответов, все минимум, все максимум, «по ключу»;
- некорректные данные: невалидные и пропущенные ответы не искажают баллы;
- валидация ввода: верный вариант принимается, мусор отвергается;
- детерминированность: два одинаковых прогона дают одинаковый результат.

Запуск: `python -m survey_engine.methodology_blocks.methodology_scenarios_selftest`
"""

import os
import random
import shutil
import tempfile
from typing import Dict, List, Tuple

from ..contracts import Answer, Question, QuestionDirection
from .factory import create_all_blocks, _default_kind
from .scales import MATCH_KEYS
from .blocks import ANSWER_ALIASES


def _answer_score(question: Question, raw: str) -> int:
    score = question.scoring_map.get(raw, 0)
    if question.direction == QuestionDirection.REVERSE:
        values = list(question.scoring_map.values())
        if values:
            score = (max(values) + min(values)) - score
    return score


def _make_answers(block, mid: int, raw_by_index: Dict[int, str],
                  valid: bool = True) -> List[Answer]:
    out: List[Answer] = []
    for q in block.get_questions(mid):
        if q.local_index not in raw_by_index:
            continue
        raw = raw_by_index[q.local_index]
        out.append(Answer(
            question_id=q.id,
            raw_value=raw,
            score=_answer_score(q, raw),
            is_valid=valid,
            is_skipped=False,
        ))
    return out


def _bounds_ok(results, block, mid: int) -> List[str]:
    """Проверяет, что баллы лежат в допустимых границах шкал."""
    problems: List[str] = []
    for sc in block._specs[mid].scales:
        low = sc.min_score if sc.kind == "derived" else 0
        high = sc.max_score
        for res in results:
            if res.scale_id != sc.scale_id:
                continue
            if not (low <= res.raw_score <= high):
                problems.append(
                    f"шкала {sc.scale_id} «{sc.name}»: {res.raw_score} вне "
                    f"[{low}..{high}]")
    return problems


def _expected_raws(mid: int) -> Dict[int, List[str]]:
    out: Dict[int, List[str]] = {}
    for item, per_scale in MATCH_KEYS.get(mid, {}).items():
        for raw in per_scale.values():
            if raw not in out.setdefault(item, []):
                out[item].append(raw)
    return out


def test_methodology(block, mid: int) -> Tuple[int, List[str]]:
    """Прогоняет сценарии по одной методике. Возвращает (проверок, проблемы)."""
    problems: List[str] = []
    checks = 0
    questions = block.get_questions(mid)
    if not questions:
        return 0, [f"M{mid}: нет вопросов"]

    expected = _expected_raws(mid)

    # 1. Каждый вариант ответа каждого пункта — по одному ответу.
    for q in questions:
        for key in block.get_answer_keys(mid, q.id):
            checks += 1
            answers = _make_answers(block, mid, {q.local_index: key})
            try:
                results = block.calculate_scores(mid, answers)
            except Exception as e:
                problems.append(f"M{mid} п.{q.local_index} вариант {key!r}: {e}")
                continue
            problems.extend(f"M{mid} п.{q.local_index}: {p}" for p in _bounds_ok(results, block, mid))
            if not results:
                continue
            # вклад пункта в каждую шкалу, которой он принадлежит
            kind = block._specs[mid].scales and _default_kind(mid)
            for res in results:
                sc = next((s for s in block._specs[mid].scales
                           if s.scale_id == res.scale_id), None)
                if sc is None or q.local_index not in sc.items:
                    continue
                if kind in ("match", "multi_match"):
                    want = 1 if key == MATCH_KEYS.get(mid, {}).get(
                        q.local_index, {}).get(sc.scale_id) else 0
                else:
                    want = _answer_score(q, key)
                if res.raw_score != want:
                    problems.append(
                        f"M{mid} п.{q.local_index} вариант {key!r}: шкала "
                        f"{res.scale_id} дала {res.raw_score}, ожидалось {want}")

    # 2. Граничные сценарии: нет ответов, все минимум, все максимум.
    for name, chooser in (("нет ответов", None),
                          ("все минимум", "min"),
                          ("все максимум", "max")):
        checks += 1
        if chooser is None:
            answers: List[Answer] = []
        else:
            raw_by_index = {}
            for q in questions:
                keys = block.get_answer_keys(mid, q.id)
                if not keys:
                    continue
                scored = sorted(((_answer_score(q, k), k) for k in keys),
                                key=lambda p: p[0])
                raw_by_index[q.local_index] = (scored[0][1] if chooser == "min"
                                               else scored[-1][1])
            answers = _make_answers(block, mid, raw_by_index)
        try:
            results = block.calculate_scores(mid, answers)
        except Exception as e:
            problems.append(f"M{mid} сценарий «{name}»: {e}")
            continue
        problems.extend(f"M{mid} сценарий «{name}»: {p}"
                        for p in _bounds_ok(results, block, mid))

    # 3. Некорректные и пропущенные ответы не искажают баллы.
    checks += 1
    raw_by_index = {q.local_index: block.get_answer_keys(mid, q.id)[0]
                    for q in questions if block.get_answer_keys(mid, q.id)}
    try:
        invalid = block.calculate_scores(mid, _make_answers(block, mid, raw_by_index, valid=False))
        problems.extend(f"M{mid} невалидные ответы: {p}" for p in _bounds_ok(invalid, block, mid))
        for res in invalid:
            if res.raw_score != 0 and res.scale_id not in {s.scale_id for s in block._specs[mid].scales if s.kind == "derived"}:
                problems.append(
                    f"M{mid}: невалидные ответы дали {res.raw_score} по шкале "
                    f"{res.scale_id}, ожидался 0")
    except Exception as e:
        problems.append(f"M{mid} невалидные ответы: {e}")

    # 4. Валидация ввода.
    for q in questions:
        keys = block.get_answer_keys(mid, q.id)
        if not keys:
            continue
        checks += 1
        if not block.validate_answer(mid, q.id, keys[0]):
            problems.append(f"M{mid} п.{q.local_index}: корректный вариант "
                            f"{keys[0]!r} не принимается")
        if block.validate_answer(mid, q.id, "не вариант"):
            problems.append(f"M{mid} п.{q.local_index}: мусорный ответ принят")

    # 5. Детерминированность.
    checks += 1
    try:
        first = block.calculate_scores(mid, _make_answers(block, mid, raw_by_index))
        second = block.calculate_scores(mid, _make_answers(block, mid, raw_by_index))
        if [(r.scale_id, r.raw_score) for r in first] != \
           [(r.scale_id, r.raw_score) for r in second]:
            problems.append(f"M{mid}: повторный прогон дал другой результат")
    except Exception as e:
        problems.append(f"M{mid} повторный прогон: {e}")

    # 6. Случайные комбинации ответов (10 на методику, с фиксированным зерном).
    rng = random.Random(20260101 + mid)
    for _ in range(10):
        checks += 1
        raw_by_index = {}
        for q in questions:
            keys = block.get_answer_keys(mid, q.id)
            if keys:
                raw_by_index[q.local_index] = rng.choice(keys)
        try:
            results = block.calculate_scores(mid, _make_answers(block, mid, raw_by_index))
            problems.extend(f"M{mid} случайная комбинация: {p}"
                            for p in _bounds_ok(results, block, mid))
        except Exception as e:
            problems.append(f"M{mid} случайная комбинация: {e}")

    return checks, problems


def test_input_aliases() -> Tuple[int, List[str]]:
    """Синонимы ввода: то, что написано в вариантах ответа, принимается.

    Респондент видит «да (+)», «нет (-)», «не знаю (0)», «верно (+)»,
    «неверно (-)» — значит, он должен иметь возможность ввести слово,
    а не только знак. В базу пишется канонический ключ, по которому
    считаются баллы.
    """
    problems: List[str] = []
    checks = 0
    blocks_by_mid = {}
    for b in create_all_blocks():
        for mid in b.get_methodology_ids():
            blocks_by_mid[mid] = b

    for mid, aliases in ANSWER_ALIASES.items():
        block = blocks_by_mid.get(mid)
        if block is None:
            problems.append(f"M{mid}: нет блока для синонимов")
            continue
        questions = block.get_questions(mid)
        if not questions:
            problems.append(f"M{mid}: нет вопросов для синонимов")
            continue
        q = questions[0]
        for alias, canonical in aliases.items():
            checks += 1
            if not block.validate_answer(mid, q.id, alias):
                problems.append(f"M{mid}: синоним {alias!r} не принимается")
                continue
            got = block.normalize_answer(mid, q.id, alias)
            if got != canonical:
                problems.append(
                    f"M{mid}: синоним {alias!r} превращён в {got!r}, "
                    f"ожидался канонический ключ {canonical!r}")
            if got not in block.get_answer_keys(mid, q.id):
                problems.append(
                    f"M{mid}: канонический ключ {got!r} не входит в ключи вопроса")

    return checks, problems


def test_engine_error_isolation() -> Tuple[int, List[str]]:
    """Некорректный ответ не должен обрывать опрос.

    По решению Этапа 1: сбой методики или некорректный ответ помечаются в
    результате методики, остальные методики и спектры проходятся, сессия
    получает статус "error".
    """
    from .. import SurveyEngine, SimpleResultsCollector
    from ..contracts import NavigationAction, Respondent

    problems: List[str] = []
    checks = 0

    class BadAnswerUI:
        """Отвечает мусором на 10-й вопрос методики 1, остальное — валидно."""

        def __init__(self, blocks_by_mid):
            self.blocks = blocks_by_mid
            self.broken = False

        def show_welcome(self, m): pass
        def show_instruction(self, m): pass
        def show_question(self, q, c, t): pass
        def show_progress(self, c, t, s): pass
        def show_error(self, e): pass
        def show_results(self, s): pass
        def show_spectrum_transition(self, a, b): pass
        def show_completion(self, m): pass
        def wait_for_enter(self, hint=""): pass

        def get_answer(self, question):
            if question.methodology_id == 1 and question.local_index == 10:
                self.broken = True
                return "ерунда"
            block = self.blocks.get(question.methodology_id)
            keys = block.get_answer_keys(question.methodology_id, question.id) if block else []
            return keys[0] if keys else "+"

        def get_navigation_action(self):
            return NavigationAction.NEXT

    blocks = create_all_blocks()
    blocks_by_mid = {}
    for b in blocks:
        for mid in b.get_methodology_ids():
            blocks_by_mid[mid] = b
    ui = BadAnswerUI(blocks_by_mid)
    tmpdir = tempfile.mkdtemp(prefix="survey_scenarios_")
    collector = SimpleResultsCollector(os.path.join(tmpdir, "results.xlsx"))
    engine = SurveyEngine(ui, collector, team_id="SCENARIOS")
    for b in blocks:
        engine.register_block(b)

    respondent = Respondent()
    respondent.id = "SCEN-001"
    respondent.name = "Scenarios"
    session = engine.run_survey(respondent)

    checks += 1
    if not ui.broken:
        problems.append("мусорный ответ не был подан — сценарий не отработал")
    checks += 1
    if len(session.all_answers) != 491:
        problems.append(f"опрос прерван: ответов {len(session.all_answers)} вместо 491")
    checks += 1
    if session.status != "error":
        problems.append(f"статус сессии {session.status}, ожидался error")
    checks += 1
    m1 = next((m for sp in session.spectra_results for m in sp.methodologies
               if m.methodology_id == 1), None)
    if m1 is None or m1.is_complete:
        problems.append("методика 1 не помечена как незавершённая")
    checks += 1
    others = [m for sp in session.spectra_results for m in sp.methodologies
              if m.methodology_id != 1]
    incomplete = [m.methodology_id for m in others if not m.is_complete]
    if incomplete:
        problems.append(f"незавершённые методики, кроме 1: {incomplete}")

    shutil.rmtree(tmpdir, ignore_errors=True)

    return checks, problems


def main() -> int:
    blocks = create_all_blocks()
    total_checks = 0
    all_problems: List[str] = []

    print("=== Тестовые сценарии по методикам ===")
    for block in blocks:
        for mid in block.get_methodology_ids():
            checks, problems = test_methodology(block, mid)
            total_checks += checks
            all_problems.extend(problems)
            status = "OK" if not problems else f"ПРОБЛЕМ: {len(problems)}"
            print(f"  M{mid:>2}: {checks:>4} проверок — {status}")
            for p in problems[:5]:
                print(f"        ! {p}")

    print("\n=== Синонимы ввода (то, что видит респондент) ===")
    checks, problems = test_input_aliases()
    total_checks += checks
    all_problems.extend(problems)
    print(f"  {checks} проверок — {'OK' if not problems else f'ПРОБЛЕМ: {len(problems)}'}")
    for p in problems:
        print(f"    ! {p}")

    print("\n=== Изоляция ошибок на уровне движка ===")
    checks, problems = test_engine_error_isolation()
    total_checks += checks
    all_problems.extend(problems)
    print(f"  {checks} проверок — {'OK' if not problems else f'ПРОБЛЕМ: {len(problems)}'}")
    for p in problems:
        print(f"    ! {p}")

    print(f"\nИТОГ: {total_checks} проверок, проблем: {len(all_problems)}")
    if all_problems:
        print("=== ПРОШЛИ НЕ ВСЕ СЦЕНАРИИ ===")
        return 1
    print("=== ВСЕ СЦЕНАРИИ ПРОШЛИ ===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
