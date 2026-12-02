#!/usr/bin/env python3
"""Самотестирование методик Этапа 2: ключи, диапазоны, word-валидация."""

import json
import os
import shutil
import tempfile
from survey_engine import SurveyEngine, SimpleResultsCollector, create_all_blocks
from survey_engine._testing.console_ui import ConsoleUIHandler
from survey_engine.contracts import Respondent, Answer, QuestionDirection
from survey_engine.methodology_blocks import SCALES, REVERSE, MATCH_KEYS, MULTI_KEYS, DERIVED
from survey_engine.methodology_blocks.source_keys import (
    SOURCE_SCALES, SOURCE_REVERSE, SOURCE_MATCH, SOURCE_DERIVED,
)


def test_keys_match_source():
    """ТЗ, этап 2: ключи должны совпадать с ключами из источников.

    `source_keys.py` — независимая копия ключей, переписанная из файлов
    `Методика/`. Здесь рабочий словарь `scales.py` сверяется с этой копией:
    пункты шкал, обратные пункты, ключи совпадения и производные шкалы.
    Расхождение означает, что код разошёлся с оригиналом.
    """
    print("\n=== Сверка ключей с источниками ===")
    errors = 0

    for mid, scales in SOURCE_SCALES.items():
        work = {s["scale_id"]: s for s in SCALES.get(mid, [])}
        for sid, items in scales.items():
            got = work.get(sid)
            if got is None:
                print(f"  M{mid}: в коде нет шкалы S{sid}")
                errors += 1
                continue
            if list(got["items"]) != list(items):
                print(f"  M{mid} S{sid}: пункты в коде {got['items']}, "
                      f"в источнике {items}")
                errors += 1
        extra = set(work) - set(scales)
        if extra:
            print(f"  M{mid}: в коде есть лишние шкалы {sorted(extra)}")
            errors += 1

    for mid, items in SOURCE_REVERSE.items():
        work = list(REVERSE.get(mid, []))
        if sorted(work) != sorted(items):
            print(f"  M{mid}: обратные пункты в коде {work}, "
                  f"в источнике {items}")
            errors += 1

    for mid, scales in SOURCE_MATCH.items():
        work = MATCH_KEYS.get(mid, {})
        for sid, per_item in scales.items():
            got = {item: raws.get(sid) for item, raws in work.items()
                   if sid in raws}
            if got != per_item:
                print(f"  M{mid} S{sid}: ключи в коде {got}, "
                      f"в источнике {per_item}")
                errors += 1

    for mid, derived in SOURCE_DERIVED.items():
        work = {d["scale_id"]: d for d in DERIVED.get(mid, [])}
        for sid, left, op, right, mx in derived:
            got = work.get(sid)
            if got is None:
                print(f"  M{mid}: в коде нет производной шкалы S{sid}")
                errors += 1
                continue
            if (list(got.get("left", [])) != list(left)
                    or got.get("op", "+") != op
                    or list(got.get("right", [])) != list(right)
                    or got["max_score"] != mx):
                print(f"  M{mid} S{sid}: производная шкала в коде {got}, "
                      f"в источнике left={left} op={op} right={right} "
                      f"max={mx}")
                errors += 1

    print(f"  Сверка с источниками: {'OK' if errors == 0 else f'{errors} ошибок'}")
    return errors


def _engine_score(q, raw):
    """Повторяет подсчёт балла движком (с учётом обратного направления)."""
    s = q.scoring_map.get(raw, 0)
    if q.direction == QuestionDirection.REVERSE:
        vals = list(q.scoring_map.values())
        if vals:
            s = (max(vals) + min(vals)) - s
    return s


def _blocks_by_methodology():
    by_mid = {}
    for b in create_all_blocks():
        for mid in b.get_methodology_ids():
            by_mid[mid] = b
    return by_mid



def test_scales_registry():
    """Проверка реестра шкал: max_score, items, bands."""
    print("=== Проверка реестра шкал ===")
    errors = 0
    for mid, scales in SCALES.items():
        for s in scales:
            sid = s["scale_id"]
            items = s["items"]
            mx = s["max_score"]
            if not items:
                print(f"  M{mid} S{sid}: пустой список items")
                errors += 1
            if mx <= 0:
                print(f"  M{mid} S{sid}: max_score <= 0")
                errors += 1
    print(f"  Базовые проверки: {'OK' if errors == 0 else f'{errors} ошибок'}")
    return errors


def test_reverse_items():
    """Проверка списка обратных пунктов."""
    print("\n=== Проверка обратных пунктов ===")
    assert set(REVERSE.get(2, [])) == {2, 3, 4, 14}, "M2 reverse"
    assert set(REVERSE.get(7, [])) == {3, 5, 7, 9, 11, 15, 17, 19, 21}, "M7 reverse"
    assert set(REVERSE.get(13, [])) == {2, 5, 6, 7, 10, 13, 14, 15, 18, 19, 20}, "M13 reverse"
    assert set(REVERSE.get(16, [])) == {3, 4, 5, 7, 8, 9, 12, 16, 17}, "M16 reverse"
    assert set(REVERSE.get(20, [])) == {2, 4, 5, 6}, "M20 reverse"
    print("  REVERSE: OK")


def test_match_keys():
    """Проверка ключей совпадения M1, M4, M9."""
    print("\n=== Проверка MATCH_KEYS / MULTI_KEYS ===")
    mk1 = MATCH_KEYS.get(1, {})
    assert len(mk1) == 30, f"M1 должно быть 30 пунктов, есть {len(mk1)}"
    mk4 = MULTI_KEYS.get(4, {})
    assert len(mk4) == 10, f"M4 должно быть 10 пунктов, есть {len(mk4)}"
    for i in range(1, 11):
        assert 1 in mk4[i] and 2 in mk4[i], f"M4 пункт {i} должен иметь 2 ключа"
    mk9 = MULTI_KEYS.get(9, {})
    assert len(mk9) == 53, f"M9 должно быть 53 пункта с ключами, есть {len(mk9)}"
    print("  MATCH_KEYS/MULTI_KEYS: OK")


def test_derived_scales():
    """Проверка производных шкал."""
    print("\n=== Проверка DERIVED ===")
    d17 = DERIVED.get(17, [])
    assert len(d17) == 1, "M17 должно быть 1 производная"
    assert d17[0]["scale_id"] == 19, "ИОАД scale_id=19"
    assert d17[0]["left"] == [17] and d17[0]["op"] == "-" and d17[0]["right"] == [18], "ИОАД = 17-18"
    assert d17[0]["max_score"] == 84 and d17[0]["min_score"] == -12, "ИОАД диапазон -12..84"

    d20 = DERIVED.get(20, [])
    assert len(d20) == 3, "M20 должно быть 3 производные"
    sids = {d["scale_id"] for d in d20}
    assert sids == {5, 6, 7}, "M20 derived scale_ids 5,6,7"

    d13 = DERIVED.get(13, [])
    assert len(d13) == 1, "M13 ОЖ"
    print("  DERIVED: OK")


def test_key_coverage():
    """Каждый пункт match/multi_match-шкалы обязан иметь ключ для своей шкалы.

    Ловит класс ошибок, когда словарь ключей задан литералом с повторяющимися
    номерами пунктов — Python оставляет только последнее вхождение, и ключи
    молча теряются (именно так ломалась M9).
    """
    print("\n=== Проверка покрытия ключей ===")
    errors = 0
    for mid in (1, 4, 9, 14):
        keys = MATCH_KEYS.get(mid, {})
        for s in SCALES.get(mid, []):
            sid = s["scale_id"]
            for idx in s["items"]:
                if keys.get(idx, {}).get(sid) is None:
                    print(f"  M{mid} S{sid}: нет ключа для пункта {idx}")
                    errors += 1
    print(f"  Покрытие ключей: {'OK' if errors == 0 else f'{errors} ошибок'}")
    return errors


def test_reverse_scoring():
    """Обратный пункт: балл за высокий ответ меньше, чем за низкий."""
    print("\n=== Проверка обратного подсчёта ===")
    by_mid = _blocks_by_methodology()
    errors = 0
    for mid, items in REVERSE.items():
        block = by_mid[mid]
        for idx in items:
            q = block.get_question(mid, idx)
            if q.direction != QuestionDirection.REVERSE:
                print(f"  M{mid} п.{idx}: не помечен как REVERSE")
                errors += 1
                continue
            vals = list(q.scoring_map.values())
            if not vals:
                continue
            lo, hi = min(vals), max(vals)
            lo_key = next(k for k, v in q.scoring_map.items() if v == lo)
            hi_key = next(k for k, v in q.scoring_map.items() if v == hi)
            s_lo = _engine_score(q, lo_key)
            s_hi = _engine_score(q, hi_key)
            if not s_lo > s_hi:
                print(f"  M{mid} п.{idx}: {lo_key}->{s_lo} не больше {hi_key}->{s_hi}")
                errors += 1
    print(f"  Обратный подсчёт: {'OK' if errors == 0 else f'{errors} ошибок'}")
    return errors


def test_score_values():
    """Максимальный ответ даёт ненулевые шкалы, и балл не превышает максимум."""
    print("\n=== Проверка значений баллов ===")
    by_mid = _blocks_by_methodology()
    # ответ, дающий ненулевой (как правило максимальный) балл
    max_answer = {
        1: "+", 2: "5", 3: "4", 4: "а", 5: "5", 6: "4", 7: "3",
        8: "5", 9: "+", 10: "да", 11: "4", 12: "5", 13: "7", 14: "А",
        16: "7", 17: "5", 18: "5", 19: "5", 20: "4",
    }
    errors = 0
    for mid, raw in max_answer.items():
        block = by_mid[mid]
        answers = [
            Answer(question_id=q.id, raw_value=raw, score=_engine_score(q, raw),
                   is_valid=True, is_skipped=False)
            for q in block.get_questions(mid)
        ]
        scores = block.calculate_scores(mid, answers)
        if not scores:
            print(f"  M{mid}: шкалы не посчитаны")
            errors += 1
            continue
        if all(s.raw_score == 0 for s in scores):
            print(f"  M{mid}: все шкалы равны нулю")
            errors += 1
        for s in scores:
            if s.raw_score > s.max_possible_score:
                print(f"  M{mid} S{s.scale_id}: {s.raw_score} > максимум {s.max_possible_score}")
                errors += 1
    print(f"  Значения шкал: {'OK' if errors == 0 else f'{errors} ошибок'}")
    return errors


def test_derived_scales_present():
    """Производные шкалы реально попадают в результат подсчёта (M17, M20)."""
    print("\n=== Проверка производных шкал в результате ===")
    by_mid = _blocks_by_methodology()
    errors = 0
    for mid, expected_sids in ((17, {19}), (20, {5, 6, 7})):
        block = by_mid[mid]
        answers = [
            Answer(question_id=q.id, raw_value="5", score=_engine_score(q, "5"),
                   is_valid=True, is_skipped=False)
            for q in block.get_questions(mid)
        ]
        sids = {s.scale_id for s in block.calculate_scores(mid, answers)}
        missing = expected_sids - sids
        if missing:
            print(f"  M{mid}: нет производных шкал {sorted(missing)}")
            errors += 1
    print(f"  Производные шкалы: {'OK' if errors == 0 else f'{errors} ошибок'}")
    return errors


def test_methodology_counts():
    """Проверка количества пунктов по методикам."""
    print("\n=== Проверка количеств пунктов ===")
    from survey_engine.methodology_blocks import TEXTS
    expected = {
        1: 30, 2: 16, 3: 10, 4: 10, 5: 24, 6: 30, 7: 23,
        8: 32, 9: 57, 10: 75, 11: 12, 12: 34, 13: 20, 14: 10,
        15: 15, 16: 18, 17: 26, 18: 21, 19: 20, 20: 8,
    }
    for mid, exp in expected.items():
        actual = len(TEXTS.get(mid, {}))
        assert actual == exp, f"M{mid}: ожидалось {exp} пунктов, есть {actual}"
    print("  Количества: OK")


def test_spectrum_coverage():
    """Проверка покрытия всех спектров и методик."""
    print("\n=== Проверка спектров ===")
    from survey_engine.methodology_blocks import create_all_blocks
    blocks = create_all_blocks()
    assert len(blocks) == 9, f"Должно быть 9 спектров, есть {len(blocks)}"
    all_mids = []
    for b in blocks:
        mids = b.get_methodology_ids()
        all_mids.extend(mids)
    assert sorted(all_mids) == list(range(1, 21)), f"Методики 1..20, есть {sorted(all_mids)}"
    print(f"  Спектры: {len(blocks)} блоков, все 20 методик")


def test_instructions_complete():
    """ТЗ, этап 1: «инструкцию и вопросы» — инструкция должна быть у каждой
    из 20 методик, а в текстах не должно быть названий методик и авторов."""
    print("\n=== Инструкции и анонимность текстов ===")
    import re
    from .factory import METHOD_NAMES
    from .instructions import INSTRUCTIONS, AUTHORED_INSTRUCTIONS

    by_mid = _blocks_by_methodology()

    # 1. Инструкция есть у всех 20 методик (18 из источника + 2 авторские).
    missing = [mid for mid in range(1, 21)
               if not (by_mid[mid].get_instruction(mid) or "").strip()]
    assert not missing, f"нет инструкции у методик: {missing}"
    assert set(INSTRUCTIONS) == set(range(1, 21)), \
        f"в instructions.py не 20 методик: {sorted(INSTRUCTIONS)}"
    assert AUTHORED_INSTRUCTIONS == {4, 7}, \
        f"ожидались авторские инструкции M4 и M7: {sorted(AUTHORED_INSTRUCTIONS)}"

    # 2. Анонимность: официальных названий методик в текстах нет.
    for mid in range(1, 21):
        name = METHOD_NAMES[mid]
        instr = by_mid[mid].get_instruction(mid) or ""
        joined = (instr + "\n" +
                  "\n".join(q.text for q in by_mid[mid].get_questions(mid)))
        assert name.lower() not in joined.lower(), \
            f"M{mid}: в тексте встречается название методики «{name}»"

    # 3. Анонимность: фамилии авторов (шаблон «И. О. Фамилия») в текстах нет.
    author_re = re.compile(r"[А-ЯЁ]\.\s*[А-ЯЁ]\.\s*[А-ЯЁ][а-яё]{3,}")
    for mid in range(1, 21):
        instr = by_mid[mid].get_instruction(mid) or ""
        joined = (instr + "\n" +
                  "\n".join(q.text for q in by_mid[mid].get_questions(mid)))
        hit = author_re.search(joined)
        assert hit is None, \
            f"M{mid}: в тексте встречается упоминание автора: «{hit.group(0)}»"

    print("  Инструкции: OK (у всех 20 методик; 18 из источника, "
          "M4/M7 — авторские)")
    print("  Анонимность текстов: OK (названий методик и авторов нет)")


def test_conclusion_variants():
    """Задание практики, этап 2 («Разработчик (2)»): «несколько вариантов
    текстовых выводов для разных уровней». У каждой рассчитанной шкалы
    должно быть 3 формулировки одного уровня; основная — в `conclusion`."""
    print("\n=== Варианты текстовых выводов ===")
    from .scales import SCALES, DERIVED

    by_mid = _blocks_by_methodology()
    total_scales = 0
    for mid in range(1, 21):
        block = by_mid[mid]
        questions = block.get_questions(mid)
        if not questions:
            continue
        # ответы: первый допустимый вариант каждого пункта
        answers = []
        for q in questions:
            raw = next(iter(q.scoring_map), None)
            if raw is None:
                continue
            answers.append(Answer(question_id=q.id, raw_value=raw,
                                   score=_engine_score(q, raw),
                                   is_valid=True, is_skipped=False))
        results = block.calculate_scores(mid, answers)
        # производная шкала не добавляется, если её scale_id уже есть среди
        # базовых (M13 «ОЖ» описана в SCALES как сумма пунктов 1..20)
        base_ids = {s["scale_id"] for s in SCALES.get(mid, [])}
        expected = len(base_ids) + sum(
            1 for d in DERIVED.get(mid, []) if d["scale_id"] not in base_ids)
        assert len(results) == expected, \
            f"M{mid}: рассчитано {len(results)} шкал, ожидалось {expected}"
        for r in results:
            variants = r.conclusion_variants
            assert len(variants) == 3, \
                f"M{mid} S{r.scale_id}: вариантов вывода {len(variants)}, " \
                f"ожидалось 3"
            assert all(v and v.strip() for v in variants), \
                f"M{mid} S{r.scale_id}: пустой вариант вывода"
            assert len(set(variants)) == 3, \
                f"M{mid} S{r.scale_id}: варианты вывода повторяются"
            assert r.conclusion == variants[0], \
                f"M{mid} S{r.scale_id}: conclusion не совпадает с первым " \
                f"вариантом"
            assert r.conclusion.strip(), \
                f"M{mid} S{r.scale_id}: пустой основной вывод"
            total_scales += 1
    print(f"  Варианты вывода: OK ({total_scales} шкал, по 3 формулировки "
          f"у каждой)")


def test_key_integrity():
    """Рантайм-проверка ключей (ТЗ, этап 2: «ошибка в ключах»).

    Рабочий набор должен быть согласован; заведомо испорченный ключ —
    обнаружен (проверка не молчит).
    """
    print("\n=== Проверка целостности ключей (validate_keys) ===")
    from survey_engine.methodology_blocks import create_all_blocks, validate_keys
    from survey_engine.methodology_blocks.scales import MATCH_KEYS

    blocks = create_all_blocks()
    problems = validate_keys(blocks)
    for p in problems:
        print(f"  ! {p}")
    assert problems == [], f"ключи рабочего набора: {problems}"

    # Ключ с ответом, которого нет среди допустимых, обязан быть замечен.
    original = MATCH_KEYS[1][1][4]
    try:
        MATCH_KEYS[1][1][4] = "х"
        broken = validate_keys(create_all_blocks())
        assert any("«х»" in p for p in broken), \
            f"испорченный ключ не обнаружен: {broken}"
    finally:
        MATCH_KEYS[1][1][4] = original
    print("  Целостность ключей: OK")


def test_docs_keys():
    """ТЗ, п. 2: ключи к методике должны быть в документации, а не только
    в коде. Проверяем, что генератор выводит таблицу ключей у каждой
    методики и конкретные строки совпадают с ключами в `scales.py`."""
    print("\n=== Документация: ключи по пунктам ===")
    from .methodology_docs import build_methodology_docs

    text = build_methodology_docs()
    assert text.count("**Ключи и формула подсчёта:**") == 20, \
        "раздел «Ключи и формула подсчёта» должен быть у всех 20 методик"
    samples = [
        "| 1 | «-» | 4. Альтруистические эмоции |",           # M1
        "| 10 | «г» | 1. Когнитивная рефлексия (CRT-r) |",    # M4
        "| 57 | «+» | 5. Самососледовательность |",           # M9
        "| 1 | «Б» | 2. Стиль «Люди» |",                      # M14
    ]
    for sample in samples:
        assert sample in text, f"в документации нет строки ключа: {sample}"

    # M15: ключ из источника (ручная оценка) должен быть в документации.
    assert "Максимальная сумма — 46 баллов" in text, \
        "в документации нет правила подсчёта M15 (максимум 46 баллов)"
    assert "| 5 | а) Самый светлый — Вова; б) Самый старший — Коля; " \
           "в) Выше всех — Сергей |" in text, \
        "в документации нет ключа M15 по заданию 5"
    assert "Проверяемые категории умений:" in text, \
        "в документации нет категорий умений M15"

    # M15 — 15 заданий, максимумы в сумме дают 46 баллов.
    from .methodology_docs import MANUAL_KEYS
    rows = MANUAL_KEYS[15]["rows"]
    assert len(rows) == 15, "ключ M15 должен содержать 15 заданий"
    total = 0
    for _, _, _, points in rows:
        tail = points.split("макс.")[-1].strip(" )")
        total += int(tail)
    assert total == 46, f"сумма максимумов M15 = {total}, ожидалось 46"

    # Критерии ручной оценки (форма психолога) должны совпадать с ключом.
    from .methodology_docs import MANUAL_CRITERIA
    assert len(MANUAL_CRITERIA) == 15, "критерии M15 должны покрывать 15 заданий"
    crit_total = sum(mx for crits in MANUAL_CRITERIA.values() for _, mx in crits)
    assert crit_total == 46, f"сумма максимумов критериев M15 = {crit_total}, ожидалось 46"
    for task, _, _, points in rows:
        key_max = int(points.split("макс.")[-1].strip(" )"))
        crit_max = sum(mx for _, mx in MANUAL_CRITERIA[task])
        assert crit_max == key_max, (f"M15, задание {task}: критерии дают "
                                     f"{crit_max}, в ключе {key_max}")

    print("  Ключи в документации: OK (20 методик, выборочные строки совпали)")
    print("  Ключ M15 (ручная оценка): OK (15 заданий, сумма максимумов 46)")
    print("  Критерии M15 для формы психолога: OK (46 баллов)")


def run_engine_selftest():
    """Полный прогон движка с авто-ответами (smoke test)."""
    print("\n=== Smoke test движка (авто-ответы) ===")
    from survey_engine import SurveyEngine, SimpleResultsCollector, create_all_blocks
    from survey_engine._testing.console_ui import ConsoleUIHandler
    from survey_engine.contracts import Respondent

    class AutoUI:
        def __init__(self):
            self.instructions: list = []
            self.question_methodologies: list = []

        def show_welcome(self, msg): pass

        def show_instruction(self, msg):
            self.instructions.append(msg)

        def show_question(self, q, cur, tot):
            self.question_methodologies.append(q.methodology_id)
        def show_progress(self, cur, tot, name): pass
        def show_error(self, err): pass
        def show_results(self, sess): pass
        def show_spectrum_transition(self, from_s, to_s): pass
        def show_completion(self, msg): pass
        def wait_for_enter(self, hint=""): pass

        def get_answer(self, question):
            mid = question.methodology_id
            at = question.answer_type
            if at.value == "YES_NO_DONT_KNOW":
                if mid == 1:
                    return "+"       # M1: +/-/0
                if mid == 9:
                    return "+"       # M9: ключ записан знаками +/-
                return "да"          # M10: да/иногда/нет
            if at.value == "MULTIPLE_CHOICE_4":
                if mid == 14:
                    # M14: в каждой паре только две буквы — берём первую
                    # из вариантов именно этого вопроса.
                    return question.options[0][0] if question.options else "А"
                return "а"           # M4
            if at.value == "LIKERT_7":
                if mid == 7:
                    return "1"       # M7: ключи -3..3
                return "4"           # M13, M16
            if at.value == "LIKERT_4_QUALITY":
                return "2"
            if at.value == "LIKERT_4_FREQUENCY":
                return "2"
            if at.value == "LIKERT_5":
                return "3"
            if at.value == "LIKERT_5_META":
                return "текст"
            return "1"

        def get_navigation_action(self):
            from survey_engine.contracts import NavigationAction
            return NavigationAction.NEXT

    print("  Запуск полного опроса (авто-UI)...")
    ui = AutoUI()
    # результат теста пишем во временную папку — корень проекта не засоряем
    tmpdir = tempfile.mkdtemp(prefix="survey_selftest_")
    collector = SimpleResultsCollector(os.path.join(tmpdir, "selftest_results.xlsx"))
    engine = SurveyEngine(ui, collector, team_id="SELFTEST")

    for block in create_all_blocks():
        engine.register_block(block)

    respondent = Respondent()
    respondent.id = "SELFTEST-001"
    respondent.name = "AutoTest"
    respondent.metadata = {"group": "selftest"}

    session = engine.run_survey(respondent)
    print(f"  Статус: {session.status}")
    print(f"  Спектров: {len(session.spectra_results)}, Ответов: {len(session.all_answers)}")

    # Перед первой позицией каждой методики должна показываться инструкция,
    # и в её тексте не должен встречаться номер методики.
    method_order = []
    for mid in ui.question_methodologies:
        if not method_order or method_order[-1] != mid:
            method_order.append(mid)
    assert method_order == list(range(1, 21)), \
        f"порядок методик в опросе: {method_order}"
    assert len(ui.instructions) == len(method_order), \
        f"инструкций показано {len(ui.instructions)}, ожидалось {len(method_order)}"

    import re
    number_re = re.compile(r"\b[МM]\s*\d+\b|\bметодик[а-яё]*\s*(?:№\s*)?\d+",
                           re.IGNORECASE)
    numbered = [msg for msg in ui.instructions if number_re.search(msg)]
    assert not numbered, f"в инструкции указан номер методики: {numbered[:1]}"
    print(f"  Инструкции: {len(ui.instructions)} (перед каждой методикой, без номеров)")

    portrait = collector.build_portrait(session)
    print(f"  Портрет: {len(portrait.spectra)} спектров, полный={portrait.is_complete}")

    assert len(portrait.spectra) == 9, f"Портрет: 9 спектров, есть {len(portrait.spectra)}"
    for sp in portrait.spectra:
        assert sp.is_complete, f"Спектр {sp.spectrum_id} не полный"
    print("  Движок: OK (все спектры пройдены)")

    shutil.rmtree(tmpdir, ignore_errors=True)


def main():
    test_scales_registry()
    test_reverse_items()
    test_match_keys()
    test_derived_scales()
    assert test_key_coverage() == 0
    assert test_keys_match_source() == 0
    test_key_integrity()
    test_docs_keys()
    test_instructions_complete()
    test_conclusion_variants()
    assert test_reverse_scoring() == 0
    assert test_score_values() == 0
    assert test_derived_scales_present() == 0
    test_methodology_counts()
    test_spectrum_coverage()
    run_engine_selftest()
    print("\n=== ВСЕ ТЕСТЫ ПРОШЛИ ===")


if __name__ == "__main__":
    main()