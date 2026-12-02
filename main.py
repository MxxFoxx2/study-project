#!/usr/bin/env python3
"""
Точка входа системы психологической диагностики.
Этап 2: 20 методик, 9 спектров.
"""

from survey_engine import (
    SurveyEngine, ConsoleUIHandler, SimpleResultsCollector,
    create_all_blocks, validate_keys, Respondent
)
from survey_engine.contracts import (
    Question, ScaleResult, AnswerType, QuestionDirection
)
from survey_engine.interfaces import IThematicBlock


def main(
    respondent_id: str = "",
    default_name: str = "Не указано",
    default_group: str = "",
):
    """Запускает опрос; при отсутствии ID генерирует его автоматически."""
    print("=== Система психологической диагностики ===")
    print("Этап 2: 20 методик, 9 спектров\n")

    ui = ConsoleUIHandler(colored=True)
    collector = SimpleResultsCollector("results.xlsx")

    engine = SurveyEngine(ui, collector, team_id="Команда 1")

    print("Регистрация тематических блоков...")
    blocks = create_all_blocks()
    collector.set_questions(blocks)  # тексты вопросов для листа «Ответы»
    registered = 0
    for block in blocks:
        engine.register_block(block)
        print(f"  ✓ Спектр {block.get_spectrum_id()}: {block.get_spectrum_name()} "
              f"({len(block.get_methodology_ids())} методик)")
        registered += 1

    problems = validate_keys(blocks)
    if problems:
        print("\n[ВНИМАНИЕ] Проверка ключей нашла расхождения:")
        for problem in problems:
            print(f"  ! {problem}")
        print("  Опрос будет продолжен, но результаты по этим шкалам "
              "требуют проверки.")
    else:
        print("Проверка ключей: OK (ключи согласованы с пунктами и шкалами)")

    print(f"\nВсего зарегистрировано спектров: {registered}")
    print("Запуск полного опроса...")

    respondent = Respondent(id=respondent_id) if respondent_id else Respondent()
    respondent.name = ui.get_respondent_name(default_name)
    respondent.metadata = {"group": ui.get_respondent_group(default_group)}

    print(f"\nРеспондент: {respondent.name} (ID: {respondent.id})")
    ui.wait_for_enter("\nНажмите Enter для начала опроса...")

    session = engine.run_survey(respondent)

    print("\n=== ОПРОС ЗАВЕРШЁН ===")
    print(f"Статус: {session.status}")
    print(f"Всего спектров: {len(session.spectra_results)}")
    print(f"Всего ответов: {len(session.all_answers)}")
    completed_spectra = sum(1 for s in session.spectra_results if s.is_complete)
    print(f"Завершено спектров: {completed_spectra}/{len(session.spectra_results)}")

    ui.show_results(session)

    print("\nФормирование «Портрета личности»...")
    try:
        portrait = collector.build_portrait(session)
        collector.export_portrait(portrait, "portrait.xlsx")
        ui.show_portrait(portrait)
    except Exception as e:
        print(f"Не удалось сформировать портрет: {e}")

    print("\nРезультаты сохранены в results.xlsx")
    print("Портрет личности сохранён в portrait.xlsx")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nПрервано пользователем.")
    except Exception as e:
        print(f"\nНепредвиденная ошибка: {e}")
        import traceback
        traceback.print_exc()