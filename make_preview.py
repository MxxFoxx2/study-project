#!/usr/bin/env python3
"""Генерирует демонстрационные Excel-файлы выгрузки без ручного прохождения опроса.

Запуск:
    python make_preview.py

Создаёт в каталоге проекта:
    preview_results.xlsx   — results.xlsx в формате реальной выгрузки
    preview_portrait.xlsx  — portrait.xlsx в формате реальной выгрузки

Данные synthetic: все 491 вопрос отвечаются автоматически валидными
ответами, поэтому шкалы, баллы и текстовые выводы считаются настоящим
движком. Файлы можно открыть в Excel и посмотреть структуру листов.
"""

import os
from datetime import datetime

from survey_engine import SurveyEngine, SimpleResultsCollector, create_all_blocks
from survey_engine.contracts import NavigationAction, Respondent

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


class AutoUI:
    """Автоматически отвечает на вопросы, не печатая ничего в консоль."""

    def show_welcome(self, msg): pass
    def show_instruction(self, msg): pass
    def show_question(self, q, cur, tot): pass
    def show_progress(self, cur, tot, name): pass
    def show_error(self, err): pass
    def show_results(self, sess): pass
    def show_spectrum_transition(self, from_s, to_s): pass
    def show_completion(self, msg): pass
    def wait_for_enter(self, hint=""): pass

    def get_answer(self, question):
        mid = question.methodology_id
        answer_type = question.answer_type.value

        if answer_type == "YES_NO_DONT_KNOW":
            return "+" if mid in (1, 9) else "да"
        if answer_type == "MULTIPLE_CHOICE_4":
            if mid == 14:
                return question.options[0][0] if question.options else "А"
            return "а"
        if answer_type == "LIKERT_7":
            return "1" if mid == 7 else "4"
        if answer_type in ("LIKERT_4_QUALITY", "LIKERT_4_FREQUENCY"):
            return "2"
        if answer_type == "LIKERT_5":
            return "3"
        if answer_type == "LIKERT_5_META":
            return "текст"
        return "1"

    def get_navigation_action(self):
        return NavigationAction.NEXT


def main() -> int:
    results_path = os.path.join(BASE_DIR, "preview_results.xlsx")
    portrait_path = os.path.join(BASE_DIR, "preview_portrait.xlsx")

    collector = SimpleResultsCollector(results_path)
    engine = SurveyEngine(AutoUI(), collector, team_id="Команда 1")
    blocks = create_all_blocks()
    collector.set_questions(blocks)  # чтобы в «Ответы» попал текст вопросов
    for block in blocks:
        engine.register_block(block)

    respondent = Respondent()
    respondent.id = "PREVIEW-001"
    respondent.name = "Иванов Иван Иванович"
    respondent.metadata = {"group": "ИС-25-21С"}

    session = engine.run_survey(respondent)
    portrait = collector.build_portrait(session)
    ok_results = collector.submit_session(session)
    ok_portrait = collector.export_portrait(portrait, portrait_path)
    if not ok_portrait and "Permission denied" in collector.get_last_error():
        # Файл открыт в Excel — пишем под другим именем, не прерывая генерацию.
        portrait_path = os.path.join(
            BASE_DIR, f"preview_portrait_{datetime.now():%H-%M-%S}.xlsx")
        ok_portrait = collector.export_portrait(portrait, portrait_path)

    print(f"Статус сессии: {session.status}")
    print(f"Спектров: {len(session.spectra_results)}, "
          f"методик: {sum(len(s.methodologies) for s in session.spectra_results)}, "
          f"ответов: {len(session.all_answers)}")
    print(f"Результаты: {results_path} ({'OK' if ok_results else collector.get_last_error()})")
    print(f"Портрет:    {portrait_path} ({'OK' if ok_portrait else collector.get_last_error()})")
    return 0 if ok_results and ok_portrait else 1


if __name__ == "__main__":
    raise SystemExit(main())
