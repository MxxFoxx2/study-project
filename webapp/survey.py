"""Логика веб-опросника поверх существующего движка `survey_engine`.

Шаги строятся из тех же блоков, что и полный прогон движка: перед каждой
методикой — инструкция (без номера методики), затем все её вопросы.
Ответы сохраняются в БД по шагам, а в конце по ним воспроизводится
полноценная сессия движка — так баллы, шкалы и Excel-выгрузка считаются
по тем же правилам, что и в любом другом прогоне.
"""

import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List

from flask import current_app, has_app_context

from survey_engine import SurveyEngine, SimpleResultsCollector, create_all_blocks
from survey_engine.contracts import (
    NavigationAction, QuestionDirection, Respondent,
)
from survey_engine.interfaces import IUIHandler

RESULTS_DIR_NAME = "results"


@lru_cache(maxsize=1)
def get_blocks():
    """Блоки методик (одинаковый порядок для всех запросов)."""
    return create_all_blocks()


def _subprompts(text: str) -> List[str]:
    """Метки под-вопросов задания M15: а), б), а.1. и т.п."""
    seen = []
    for marker in re.findall(r"[а-в](?:\.\d)?[).]", text):
        if marker not in seen:
            seen.append(marker)
    return seen


@lru_cache(maxsize=1)
def get_steps() -> List[Dict[str, Any]]:
    """Плоский список шагов: инструкция + вопросы каждой методики."""
    steps: List[Dict[str, Any]] = []
    for block in get_blocks():
        spectrum_id = block.get_spectrum_id()
        spectrum_name = block.get_spectrum_name()
        for mid in block.get_methodology_ids():
            steps.append({
                "kind": "instruction",
                "spectrum_id": spectrum_id,
                "spectrum_name": spectrum_name,
                "methodology_id": mid,
                "method_question_count": block.get_question_count(mid),
                "text": block.get_instruction(mid) or "",
            })
            for index in range(block.get_question_count(mid)):
                question = block.get_question(mid, index + 1)
                keys = list(block.get_answer_keys(mid, question.id))
                options = list(question.options)
                choices = [
                    {
                        "value": key,
                        "label": options[i] if i < len(options) else key,
                    }
                    for i, key in enumerate(keys)
                ]
                steps.append({
                    "kind": "question",
                    "spectrum_id": spectrum_id,
                    "spectrum_name": spectrum_name,
                    "methodology_id": mid,
                    "question_id": question.id,
                    "local_index": index + 1,
                    "method_question_count": block.get_question_count(mid),
                    "text": question.text,
                    "answer_type": question.answer_type.value,
                    "hint": block.get_answer_format_hint(mid, question.id),
                    "free_text": not keys,
                    "prompts": _subprompts(question.text) if not keys else [],
                    "choices": choices,
                })
    return steps


@lru_cache(maxsize=1)
def question_count() -> int:
    """Число вопросов без инструкций (инструкции — только экраны)."""
    return sum(1 for s in get_steps() if s["kind"] == "question")


def questions_before(steps: List[Dict[str, Any]], index: int) -> int:
    """Сколько вопросов было до шага index; инструкции не учитываются."""
    return sum(1 for step in steps[:index] if step["kind"] == "question")


def question_percent(answered: int) -> float:
    """Процент пройденных вопросов с одним знаком после запятой."""
    total = question_count()
    if not total:
        return 0.0
    return round(min(answered, total) / total * 100, 1)


@lru_cache(maxsize=1)
def questions_by_id() -> Dict[int, Any]:
    result = {}
    for step in get_steps():
        if step["kind"] == "question":
            result[step["question_id"]] = step
    return result


def validate_answer(raw: str, step: Dict[str, Any]) -> str:
    """Проверяет ответ блоком и возвращает каноническое значение."""
    mid = step["methodology_id"]
    block = next(b for b in get_blocks() if mid in b.get_methodology_ids())
    if not raw.strip() or not block.validate_answer(mid, step["question_id"], raw):
        raise ValueError(f"Неверный ответ. {step['hint']}")
    return block.normalize_answer(mid, step["question_id"], raw)


def compute_score(question, raw_answer: str) -> int:
    """То же правило подсчёта балла, что в движке (включая обратные пункты)."""
    score = question.scoring_map.get(raw_answer, 0)
    if question.direction == QuestionDirection.REVERSE:
        values = list(question.scoring_map.values())
        if values:
            score = (max(values) + min(values)) - score
    from survey_engine.methodology_blocks.factory import match_score
    return match_score(question.methodology_id, question.id, raw_answer, score)


def results_dir() -> Path:
    """Каталог выгрузки рядом с текущей БД (в тестах — рядом с временной)."""
    db_path = (current_app.config.get("DB_PATH") if has_app_context()
               else None)
    path = Path(db_path).parent / RESULTS_DIR_NAME if db_path else Path(RESULTS_DIR_NAME)
    path.mkdir(parents=True, exist_ok=True)
    return path


class ReplayUI(IUIHandler):
    """UI для движка: отдаёт уже собранные через веб ответы по порядку."""

    def __init__(self, answers: Dict[str, str]):
        self.answers = answers

    def show_welcome(self, message): pass
    def show_instruction(self, instruction): pass
    def show_question(self, question, current, total): pass
    def show_progress(self, current, total, spectrum_name): pass
    def show_error(self, error): pass
    def show_results(self, session): pass
    def show_portrait(self, portrait): pass
    def show_spectrum_transition(self, from_spectrum, to_spectrum): pass
    def show_completion(self, message): pass

    def get_answer(self, question) -> str:
        return self.answers.get(str(question.id), "")

    def get_navigation_action(self):
        return NavigationAction.NEXT


def finish_survey(user: Dict[str, Any], answers: Dict[str, str]) -> Dict[str, Any]:
    """Воспроизводит сессию движком, строит портрет, пишет Excel и сводку."""
    blocks = get_blocks()
    folder = results_dir()
    base = str(user["username"])
    results_path = str(folder / f"{base}_results.xlsx")
    portrait_path = str(folder / f"{base}_portrait.xlsx")

    collector = SimpleResultsCollector(results_path)
    collector.set_questions(blocks)
    engine = SurveyEngine(ReplayUI(answers), collector, team_id="Web")
    for block in blocks:
        engine.register_block(block)

    respondent = Respondent()
    respondent.id = f"WEB-{str(user['username']).upper()}"
    respondent.name = user["full_name"]
    respondent.metadata = {"group": user["group_code"]}

    session = engine.run_survey(respondent)
    portrait = collector.build_portrait(session)
    collector.export_portrait(portrait, portrait_path)

    problems = []
    for spec in session.spectra_results:
        for method in spec.methodologies:
            if method.error_message:
                problems.append(
                    f"{spec.spectrum_name}: {method.error_message}")
    problems.extend(portrait.problems)

    summary = {
        "status": session.status,
        "spectra": len(session.spectra_results),
        "completed_spectra": sum(1 for s in session.spectra_results if s.is_complete),
        "answers": len(session.all_answers),
        "scales": [
            {
                "spectrum": spec.spectrum_name,
                "methodology": method.methodology_name,
                "name": scale.scale_name,
                "score": scale.raw_score,
                "max": scale.max_possible_score,
                "interpretation": scale.interpretation,
                "variants": list(scale.conclusion_variants),
            }
            for spec in session.spectra_results
            for method in spec.methodologies
            for scale in method.scales
        ],
        "problems": problems,
        "results_path": results_path,
        "portrait_path": portrait_path,
    }
    return {"session_id": session.session_id, "summary": summary}
