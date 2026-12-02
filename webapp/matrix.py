# -*- coding: utf-8 -*-
"""Сводная матрица шкал по всем завершившим опрос (ТЗ, этапы 3–4; SPSS).

Собирается из БД без запуска веб-сервера:

    python -m webapp.matrix

Результат в `webapp/results/`:

  * `scales_matrix.xlsx` — лист «Матрица» (строка = студент, столбцы = шкалы)
    и лист «Замечания»; коды для SPSS — только в CSV и легенде;
  * `scales_matrix.csv` — те же данные с ASCII-кодами колонок для SPSS;
  * `matrix_legend.csv` — расшифровка кодов.

Первичные ответы остаются в `webapp/results/<логин>_results.xlsx`, портрет —
в `<логин>_portrait.xlsx`; здесь сводится только итог по шкалам.
"""

import argparse
import csv
import json
import os
from typing import Dict, List, Tuple

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from survey_engine.formatting import human_datetime
from survey_engine.levels import LEVEL_STYLES, level_class

from .db import (connect, default_db_path, get_manual_assessment, get_progress,
                 list_users)

META = ["Логин", "ФИО", "Группа", "Завершён", "Ответов", "Спектров",
        "M15, баллов"]
CSV_META = ["login", "full_name", "group", "completed_at",
            "answers", "spectra", "m15_manual_total"]


def _column_codes(canonical: List[Tuple[str, str]]) -> List[str]:
    """SPSS-совместимые коды: M01_S01, M01_S02, ... (латиница, без пробелов)."""
    from survey_engine.methodology_blocks.factory import METHOD_NAMES
    name_to_id = {name: mid for mid, name in METHOD_NAMES.items()}
    counters: Dict[str, int] = {}
    codes = []
    for method, _scale in canonical:
        mid = name_to_id.get(method, 0)
        counters[method] = counters.get(method, 0) + 1
        codes.append(f"M{mid:02d}_S{counters[method]:02d}")
    return codes


def build_matrix(db_path: str = ""):
    """Возвращает (пары методика→шкала, коды, строки, замечания)."""
    conn = connect(db_path or default_db_path())
    canonical: List[Tuple[str, str]] = []
    rows: List[dict] = []
    warnings: List[str] = []

    for user in list_users(conn):
        progress = get_progress(conn, user["id"])
        if progress is None or progress["status"] != "completed":
            continue
        summary = json.loads(progress["summary"] or "{}")
        scales = summary.get("scales", [])
        if not canonical:
            canonical = [(s["methodology"], s["name"]) for s in scales]
        by_key = {(s["methodology"], s["name"]): s for s in scales}
        if len(by_key) != len(scales):
            warnings.append(f"{user['username']}: дубликаты названий шкал")
        missing = [name for method, name in canonical if (method, name) not in by_key]
        if missing:
            warnings.append(
                f"{user['username']}: нет шкал {', '.join(missing)}")
        assessment = get_manual_assessment(conn, user["id"])

        row = {
            "Логин": user["username"],
            "ФИО": user["full_name"],
            "Группа": user["group_code"],
            "Завершён": human_datetime(progress["completed_at"]),
            "Ответов": summary.get("answers", ""),
            "Спектров": summary.get("completed_spectra", ""),
            "M15, баллов": assessment["total"] if assessment else "",
        }
        cell_levels = {}
        levels = set()
        for method, scale in canonical:
            entry = by_key.get((method, scale))
            key = f"{method} :: {scale}"
            row[key] = entry["score"] if entry else ""
            if entry:
                group = level_class(entry.get("interpretation", ""))
                cell_levels[key] = group
                levels.add(group)
        row["_cell_levels"] = cell_levels
        row["_level_set"] = " ".join(sorted(levels))
        rows.append(row)
    conn.close()

    codes = _column_codes(canonical)
    if not canonical:
        warnings.append("Нет завершивших опрос — матрица пуста.")
    return canonical, codes, rows, warnings


def write_files(out_dir: str, canonical: List[Tuple[str, str]], codes: List[str],
                rows: List[dict], warnings: List[str]) -> List[str]:
    os.makedirs(out_dir, exist_ok=True)
    xlsx_path = os.path.join(out_dir, "scales_matrix.xlsx")
    csv_path = os.path.join(out_dir, "scales_matrix.csv")
    legend_path = os.path.join(out_dir, "matrix_legend.csv")

    lookup_keys = [f"{method} :: {scale}" for method, scale in canonical]
    human_header = [f"{method} · {scale}" for method, scale in canonical]

    wb = Workbook()
    ws = wb.active
    ws.title = "Матрица"
    ws.append(META + human_header)
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="305496")
    for row in rows:
        ws.append([row.get(key, "") for key in META + lookup_keys])
        cell_levels = row.get("_cell_levels", {})
        for offset, key in enumerate(lookup_keys, len(META) + 1):
            style = LEVEL_STYLES.get(cell_levels.get(key, "neutral"))
            if not style or style["fill"] == "FFFFFF":
                continue
            cell = ws.cell(row=ws.max_row, column=offset)
            cell.fill = PatternFill("solid", fgColor=style["fill"])
            cell.font = Font(color=style["font"])
    ws.freeze_panes = "F2"
    if rows:
        ws.auto_filter.ref = ws.dimensions
    for index, width in enumerate((14, 24, 14, 32, 24, 10, 10, 14), 1):
        ws.column_dimensions[ws.cell(row=1, column=index).column_letter].width = width
    for index in range(len(META) + 1, len(META) + len(lookup_keys) + 1):
        ws.column_dimensions[ws.cell(row=1, column=index).column_letter].width = 12

    notes = wb.create_sheet("Замечания")
    notes.append(["Замечание"])
    for warning in warnings or ["Пропущенных и дублированных шкал нет."]:
        notes.append([warning])
    wb.save(xlsx_path)

    with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerow(CSV_META + codes)
        for row in rows:
            writer.writerow([row.get(key, "") for key in META + lookup_keys])

    with open(legend_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerow(["code", "methodology", "scale"])
        for (method, scale), code in zip(canonical, codes):
            writer.writerow([code, method, scale])

    return [xlsx_path, csv_path, legend_path]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Матрица шкал всех респондентов")
    parser.add_argument("--db", default="", help="путь к БД (иначе WEBAPP_DB)")
    parser.add_argument("--out-dir", default="", help="каталог выгрузки")
    args = parser.parse_args(argv)

    out_dir = args.out_dir or os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "results")
    canonical, codes, rows, warnings = build_matrix(args.db)
    paths = write_files(out_dir, canonical, codes, rows, warnings)
    print(f"Респондентов в матрице: {len(rows)}; шкал: {len(codes)}")
    for warning in warnings:
        print("  ! " + warning)
    for path in paths:
        print("  записан " + path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
