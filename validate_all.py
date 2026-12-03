#!/usr/bin/env python3
"""Единый валидатор проекта (роль «Валидатор» этапа 3 практики).

Запускает все наборы проверок, добавляет структурные проверки и пишет
отчёт в `docs/ОТЧЁТ_ВАЛИДАЦИИ.md`. Работает без веб-сервера.

    python validate_all.py
"""

import argparse
import datetime
import os
import re
import subprocess
import sys
from pathlib import Path

BASE = os.path.dirname(os.path.abspath(__file__))
REPORT = os.path.join(BASE, "docs", "ОТЧЁТ_ВАЛИДАЦИИ.md")
PY = sys.executable

SUITES = (
    ("Движок опроса", [PY, "-m", "survey_engine.selftest"]),
    ("Сборщик результатов", [PY, "-m", "survey_engine.collector_selftest"]),
    ("Методики, ключи, инструкции",
     [PY, "-m", "survey_engine.methodology_blocks.methodology_selftest"]),
    ("Сценарии по 20 методикам",
     [PY, "-m", "survey_engine.methodology_blocks.methodology_scenarios_selftest"]),
    ("Веб-интерфейс и панель психолога", [PY, "-m", "webapp.selftest"]),
)


def broken_module_check():
    """Реальный негативный сценарий: мусорный ответ от сломанного блока."""
    from survey_engine.methodology_blocks.methodology_scenarios_selftest import (
        test_engine_error_isolation,
    )
    checks, problems = test_engine_error_isolation()
    return ("Сломанный блок изолирован (остальные методики считаются)",
            not problems, f"{checks} проверок, {len(problems)} проблем")


def structural_checks():
    """Проверки целостности, не требующие запуска тестовых наборов."""
    sys.path.insert(0, BASE)
    from survey_engine.methodology_blocks.factory import create_all_blocks
    from survey_engine.methodology_blocks.instructions import INSTRUCTIONS
    from survey_engine.methodology_blocks.methodology_docs import (
        MANUAL_CRITERIA, MANUAL_KEYS,
    )

    blocks = create_all_blocks()
    spectra = len(blocks)
    methods = sum(len(b.get_methodology_ids()) for b in blocks)
    questions = sum(b.get_question_count(m)
                    for b in blocks for m in b.get_methodology_ids())
    with_instructions = sum(1 for b in blocks for m in b.get_methodology_ids()
                            if b.get_instruction(m))
    criteria_total = sum(mx for items in MANUAL_CRITERIA.values()
                         for _, mx in items)
    key_max = sum(int(row[3].split("макс.")[-1].strip(" )"))
                  for row in MANUAL_KEYS[15]["rows"])
    return [
        ("9 спектров собраны", spectra == 9, str(spectra)),
        ("20 методик на месте", methods == 20, str(methods)),
        ("491 вопрос", questions == 491, str(questions)),
        ("инструкция у каждой методики", with_instructions == 20,
         f"{with_instructions}/20"),
        ("129 шкал в сводке", len(_summary_scales()) == 129,
         str(len(_summary_scales()))),
        ("критерии M15 дают 46 баллов", criteria_total == 46 == key_max,
         f"{criteria_total}/{key_max}"),
    ]


def data_integrity_checks(db_path):
    """Проверки указанной БД и сохранённой рядом с ней матрицы."""
    import json

    from openpyxl import load_workbook

    from survey_engine.methodology_blocks.methodology_docs import MANUAL_CRITERIA
    from webapp import survey as web_survey
    from webapp.db import connect, get_manual_assessment, get_progress, list_users

    conn = connect(str(db_path))
    completed = []
    problems = []
    canonical_checked = 0
    manual_checked = 0
    steps = web_survey.questions_by_id()

    for user in list_users(conn):
        progress = get_progress(conn, user["id"])
        if progress is None or progress["status"] != "completed":
            continue
        login = user["username"]
        completed.append(login)
        summary = json.loads(progress["summary"] or "{}")
        answers = json.loads(progress["answers"] or "{}")

        if len(summary.get("scales", [])) != 129:
            problems.append(f"{login}: шкал {len(summary.get('scales', []))}")
        if len(answers) != 491:
            problems.append(f"{login}: ответов {len(answers)}")
        if len(set(answers)) != len(answers):
            problems.append(f"{login}: дубли вопросов в ответах")
        if not progress["session_id"]:
            problems.append(f"{login}: нет ID сессии")
        for field in ("results_path", "portrait_path"):
            path = Path(summary.get(field, "") or "")
            if not path.is_file():
                problems.append(f"{login}: нет файла {field}")

        for qid, raw in answers.items():
            step = steps.get(int(qid))
            if step is None:
                problems.append(f"{login}: вопрос {qid} не найден")
                continue
            try:
                web_survey.validate_answer(str(raw), step)
                canonical_checked += 1
            except ValueError:
                problems.append(f"{login}: неканонический ответ на {qid}")

        assessment = get_manual_assessment(conn, user["id"])
        if assessment:
            scores = json.loads(assessment["scores"] or "{}")
            total = 0
            for task, items in MANUAL_CRITERIA.items():
                values = scores.get(str(task), [])
                if len(values) != len(items):
                    problems.append(f"{login}: M15 задание {task} — не все критерии")
                    continue
                for value, (_name, maximum) in zip(values, items):
                    if not isinstance(value, int) or not 0 <= value <= maximum:
                        problems.append(f"{login}: M15 балл вне максимума")
                        continue
                    total += value
                    manual_checked += 1
            if assessment["total"] != total:
                problems.append(f"{login}: сумма M15 {assessment['total']} != {total}")
    conn.close()

    matrix_path = db_path.parent / "results" / "scales_matrix.xlsx"
    matrix_rows = 0
    matrix_cols = 0
    if matrix_path.is_file():
        wb = load_workbook(matrix_path, read_only=True)
        values = list(wb["Матрица"].values)
        wb.close()
        if values:
            matrix_rows, matrix_cols = len(values) - 1, len(values[0])
    if matrix_rows != len(completed):
        problems.append(f"матрица: строк {matrix_rows}, завершивших {len(completed)}")
    if matrix_cols != 7 + 129:
        problems.append(f"матрица: столбцов {matrix_cols}, ожидалось 136")

    return [
        ("завершённые сессии целостны", not problems,
         f"{len(completed)} сессий, проблем: {len(problems)}"
         + (": " + "; ".join(problems[:3]) if problems else "")),
        ("ответы канонические", canonical_checked == 491 * len(completed),
         f"{canonical_checked} из {491 * len(completed)}"),
        ("оценки M15 в пределах ключей", manual_checked > 0,
         f"{manual_checked} критериев"),
        ("матрица соответствует БД", matrix_rows == len(completed)
         and matrix_cols == 136, f"{matrix_rows} строк × {matrix_cols} столбцов"),
    ]


def _summary_scales():
    """Шкалы эталонного портрета: 125 базовых + 4 производные = 129.

    Производная M13 «Общий показатель ОЖ» есть в `scales.py`, но блок её не
    выдаёт — в портрете 6 шкал СЖО, а не 7 (сверено с results.xlsx).
    """
    from survey_engine.methodology_blocks.scales import SCALES, DERIVED
    scales = [(mid, item["scale_id"], item["name"])
              for mid, items in SCALES.items() for item in items]
    derived = [(mid, item["scale_id"], item["name"])
               for mid, items in DERIVED.items() for item in items
               if not (mid == 13 and item["name"] == "Общий показатель ОЖ")]
    return scales + derived


def run_suite(name, command):
    proc = subprocess.run(
        [command[0], "-X", "utf8", *command[1:]],
        cwd=BASE, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=600,
    )
    output = proc.stdout + proc.stderr
    match = re.search(r"ИТОГ:\s*(\d+)/(\d+)\s*прошло,\s*(\d+)\s*провалено", output)
    scenarios = re.search(r"ИТОГ:\s*(\d+)\s*проверок,\s*проблем:\s*(\d+)", output)
    if match:
        passed, total, failed = match.groups()
        detail = f"{passed}/{total} прошло, {failed} провалено"
        ok = proc.returncode == 0 and int(failed) == 0
    elif scenarios:
        total, failed = scenarios.groups()
        detail = f"{total} проверок, {failed} проблем"
        ok = proc.returncode == 0 and int(failed) == 0
    elif "=== ВСЕ ТЕСТЫ ПРОШЛИ ===" in output:
        detail = "все проверки пройдены"
        ok = proc.returncode == 0
    else:
        detail = "итог не найден; код возврата " + str(proc.returncode)
        ok = proc.returncode == 0
    return name, " ".join(command[1:]), ok, detail


def build_report(results, structural):
    lines = [
        "# Отчёт валидатора",
        "",
        f"Сформирован: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "Запуск: `python validate_all.py` (без веб-сервера).",
        "",
        "## Наборы проверок",
        "",
        "| Набор | Команда | Результат | Детали |",
        "|---|---|---|---|",
    ]
    for name, command, ok, detail in results:
        lines.append(f"| {name} | `{command}` | {'OK' if ok else 'FAIL'} | {detail} |")

    lines += ["", "## Структурные и негативные проверки", "",
              "| Проверка | Результат | Факт |", "|---|---|---|"]
    for name, ok, fact in structural:
        lines.append(f"| {name} | {'OK' if ok else 'FAIL'} | {fact} |")

    lines += [
        "",
        "## Известные ограничения",
        "",
        "- Валидатор запускает готовые наборы тестов и один реальный негативный "
        "сценарий со сломанным блоком (мусорный ответ). Другие виды поломок "
        "пока проверяются только внутри тестовых наборов.",
        "- Ручная оценка M15 хранится в БД; политику «оценивать в системе или "
        "в Excel психолога» нужно согласовать с рабочей группой.",
        "- Веб-набор создаёт временную БД, проходит опрос, сохраняет оценку M15 "
        "и формирует матрицу. Проверка существующей БД включается через "
        "`--audit-db ПУТЬ`.",
    ]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Проверка движка и веб-интерфейса.")
    parser.add_argument("--audit-db", type=Path, metavar="ПУТЬ",
                        help="проверить указанную SQLite-базу и её сохранённые выгрузки")
    parser.add_argument("--no-report", action="store_true",
                        help="вывести результаты только в консоль")
    args = parser.parse_args(argv)
    if args.audit_db is not None and not args.audit_db.is_file():
        parser.error("указанный файл базы данных не найден")

    results = [run_suite(name, command) for name, command in SUITES]
    structural = structural_checks() + [broken_module_check()]
    if args.audit_db is not None:
        structural.extend(data_integrity_checks(args.audit_db))

    for name, _command, ok, detail in results:
        print(f"{'OK  ' if ok else 'FAIL'} {name}: {detail}")
    for name, ok, fact in structural:
        print(f"{'OK  ' if ok else 'FAIL'} {name}: {fact}")
    if not args.no_report:
        os.makedirs(os.path.dirname(REPORT), exist_ok=True)
        with open(REPORT, "w", encoding="utf-8") as f:
            f.write(build_report(results, structural))
        print(f"\nОтчёт: {REPORT}")
    failed = [r for r in results if not r[2]] + [c for c in structural if not c[1]]
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
