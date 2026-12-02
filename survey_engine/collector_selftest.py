"""Проверка сборщика результатов («Сборщик результатов», Этап 1).

Запуск: python -m survey_engine.collector_selftest

Покрывает требования роли из «Заданий по УП.01.01_ ПМ.01.pdf»:
    * приём результатов от всех блоков (пара реализаций на спектр);
    * корректная идентификация (от какого спектра, от какой команды);
    * обработку результата в неверном формате;
    * формирование сводного отчёта без потерь и дублей;
    * выбор лучшей реализации из пары по критериям.
"""

import os
import sys
import tempfile
from typing import List, Optional

from .contracts import (
    Answer, MethodologyResult, ScaleResult, SpectrumResult, Respondent,
    SurveySession, SpectrumDeclaration, SelectionCriteria, PersonalityPortrait,
    Question, AnswerType
)
from .collector import ResultsCollector, SimpleResultsCollector


RESULTS = []


def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond), detail))
    print(f"{'OK  ' if cond else 'FAIL'} {name}" + (f" :: {detail}" if detail else ""))


def make_answer(qid, raw="1", score=1, valid=True, skipped=False):
    return Answer(question_id=qid, raw_value=raw, score=score,
                  is_valid=valid, is_skipped=skipped)


def make_meth(mid, n_answers=5, complete=True, block_failed=False, err=""):
    meth = MethodologyResult(methodology_id=mid, methodology_name=f"М{mid}")
    meth.answers = [make_answer(mid * 100 + i) for i in range(n_answers)]
    meth.scales = [ScaleResult(1, "Шкала 1", mid, n_answers, n_answers * 5, "ок")]
    meth.is_complete = complete
    meth.block_failed = block_failed
    meth.error_message = err
    return meth


def make_spectrum(sid, methodology_ids=(1, 2), n_answers=5, complete=True,
                  name=None):
    spec = SpectrumResult(
        spectrum_id=sid,
        spectrum_name=name or f"Спектр {sid}",
        is_complete=complete
    )
    for i, mid in enumerate(methodology_ids):
        spec.methodologies.append(make_meth(mid, n_answers, complete))
    return spec


def make_session(spectra=None):
    session = SurveySession()
    session.respondent = Respondent(id="R1", name="Тестов Тест Тестович")
    session.spectra_results = spectra or []
    chars = len(session.spectra_results)
    session.all_answers = list(session.spectra_results[0].methodologies[0].answers) \
        if chars else []
    session.start_time = None
    return session


def make_collector(declarations=None):
    col = ResultsCollector()
    for d in declarations or []:
        col.declare_spectrum(d)
    return col


def t_declare_and_receive():
    col = make_collector([SpectrumDeclaration(spectrum_id=1, methodology_ids=[1, 2])])
    ok = col.submit_spectrum_result(make_spectrum(1), team_id="Команда 1")
    check("приём: результат принят", ok)
    check("приём: одна реализация", len(col.get_implementations(1)) == 1,
          str(len(col.get_implementations(1))))
    check("приём: команда сохранена",
          col.get_implementations(1)[0].team_id == "Команда 1")
    check("приём: дубль декларации отклонён",
          not col.declare_spectrum(SpectrumDeclaration(spectrum_id=1)))


def t_duplicate_spectrum_does_not_duplicate_data():
    """Приём того же спектра дважды заменяет результат, а не дублирует его."""
    col = make_collector([SpectrumDeclaration(spectrum_id=1, methodology_ids=[1, 2])])
    col.submit_spectrum_result(make_spectrum(1, n_answers=5), team_id="Команда 1")
    col.submit_spectrum_result(make_spectrum(1, n_answers=7), team_id="Команда 1")
    impls = col.get_implementations(1)
    check("дубль: одна реализация", len(impls) == 1, str(len(impls)))
    answers = impls[0].spectrum_result.methodologies[0].answers
    check("дубль: ответы не удвоились", len(answers) == 7, str(len(answers)))


def t_two_teams_same_spectrum():
    col = make_collector([SpectrumDeclaration(spectrum_id=1, methodology_ids=[1, 2])])
    col.submit_spectrum_result(make_spectrum(1, n_answers=5, complete=True),
                               team_id="Команда 1")
    col.submit_spectrum_result(make_spectrum(1, n_answers=4, complete=True),
                               team_id="Команда 2")
    check("пара: две реализации", len(col.get_implementations(1)) == 2,
          str(len(col.get_implementations(1))))
    session = make_session()
    portrait = col.build_portrait(session)
    check("пара: в портрете один результат", len(portrait.spectra) == 1,
          str(len(portrait.spectra)))
    check("пара: выбрана команда", bool(portrait.spectra[0].chosen_team_id),
          str(portrait.spectra[0].chosen_team_id))
    check("пара: выбрана лучшая (Команда 1)",
          portrait.spectra[0].chosen_team_id == "Команда 1",
          str(portrait.spectra[0].chosen_team_id))


def t_selection_prefers_correctness():
    """Корректность важнее полноты: неполная, но корректная реализация
    предпочитается полной, но с флагом сбоя блока."""
    col = make_collector([SpectrumDeclaration(spectrum_id=1, methodology_ids=[1, 2])])
    good = make_spectrum(1, n_answers=3, complete=True)
    bad = make_spectrum(1, n_answers=5, complete=True)
    for meth in bad.methodologies:
        meth.block_failed = True
        meth.error_message = "сбой подсчёта"
    col.submit_spectrum_result(bad, team_id="Сломанная")
    col.submit_spectrum_result(good, team_id="Рабочая")
    portrait = col.build_portrait(make_session())
    check("выбор: корректность выигрывает полноту",
          portrait.spectra[0].chosen_team_id == "Рабочая",
          str(portrait.spectra[0].chosen_team_id))


def t_selection_then_completeness():
    """При равной корректности побеждает более полная реализация."""
    col = make_collector([SpectrumDeclaration(spectrum_id=1, methodology_ids=[1, 2])])
    col.submit_spectrum_result(make_spectrum(1, n_answers=4, complete=True),
                               team_id="Команда А")
    col.submit_spectrum_result(make_spectrum(1, n_answers=8, complete=True),
                               team_id="Команда Б")
    portrait = col.build_portrait(make_session())
    check("выбор: полнота выигрывает при равной корректности",
          portrait.spectra[0].chosen_team_id == "Команда Б",
          str(portrait.spectra[0].chosen_team_id))


def t_selection_is_deterministic():
    """Одинаковый ввод — одинаковый выбор."""
    def run():
        col = make_collector([SpectrumDeclaration(spectrum_id=1, methodology_ids=[1, 2])])
        col.submit_spectrum_result(make_spectrum(1, n_answers=5), team_id="Команда 1")
        col.submit_spectrum_result(make_spectrum(1, n_answers=5), team_id="Команда 2")
        return col.build_portrait(make_session()).spectra[0].chosen_team_id
    first, second = run(), run()
    check("выбор: детерминирован", first == second, f"{first} vs {second}")


def t_bad_format_does_not_lose_data():
    """Результат в неверном формате отклоняется, корректный сохраняется."""
    col = make_collector([SpectrumDeclaration(spectrum_id=1, methodology_ids=[1])])
    broken = make_spectrum(1)
    broken.methodologies = ["не MethodologyResult"]
    ok = col.submit_spectrum_result(broken, team_id="Сломанная")
    good_ok = col.submit_spectrum_result(make_spectrum(1, n_answers=6),
                                         team_id="Команда 2")
    check("формат: сломанный результат отклонён", not ok)
    check("формат: ошибка зафиксирована", bool(col.get_last_error()),
          col.get_last_error()[:40])
    check("формат: корректный принят", good_ok)
    portrait = col.build_portrait(make_session())
    check("формат: портрет собран", len(portrait.spectra) == 1)
    check("формат: выбрана рабочая команда",
          portrait.spectra[0].chosen_team_id == "Команда 2",
          str(portrait.spectra[0].chosen_team_id))
    check("формат: сломанная в отклонённых",
          "Сломанная" in portrait.spectra[0].rejected_team_ids,
          str(portrait.spectra[0].rejected_team_ids))
    check("формат: проблема описана",
          any("неверном формате" in p for p in portrait.spectra[0].problems),
          str(portrait.spectra[0].problems[:1]))


def t_duplicate_answers_in_methodology():
    """Дубликаты ответов внутри методики — нарушение целостности."""
    col = make_collector([SpectrumDeclaration(spectrum_id=1, methodology_ids=[1])])
    spec = make_spectrum(1)
    spec.methodologies[0].answers = [
        make_answer(100), make_answer(100), make_answer(101)]
    ok = col.submit_spectrum_result(spec, team_id="Команда 1")
    check("целостность: дубликаты найдены", not ok)
    check("целостность: сообщено о вопросе",
          "100" in col.get_last_error(), col.get_last_error()[:50])


def t_duplicate_scale_in_methodology():
    col = make_collector([SpectrumDeclaration(spectrum_id=1, methodology_ids=[1])])
    spec = make_spectrum(1)
    spec.methodologies[0].scales = [
        ScaleResult(1, "Шкала 1", 1, 0, 10, ""),
        ScaleResult(1, "Шкала 1 копия", 1, 0, 10, ""),
    ]
    ok = col.submit_spectrum_result(spec, team_id="Команда 1")
    check("целостность: дубликат шкалы найден", not ok)
    check("целостность: назван id шкалы",
          "шкал" in col.get_last_error().lower(), col.get_last_error()[:50])


def t_missing_spectrum_reported():
    """Зáдекларированный спектр, не приславший результат, попадает в отчёт
    как проблема."""
    col = make_collector([
        SpectrumDeclaration(spectrum_id=1, methodology_ids=[1]),
        SpectrumDeclaration(spectrum_id=2, methodology_ids=[3],
                            team_id="Команда 2"),
    ])
    col.submit_spectrum_result(make_spectrum(1, methodology_ids=[1]), team_id="Команда 1")
    portrait = col.build_portrait(make_session())
    check("пропуск: оба спектра в отчёте", len(portrait.spectra) == 2,
          str(len(portrait.spectra)))
    second = portrait.spectra[1]
    check("пропуск: спектр без результата отмечен",
          second.spectrum_id == 2 and not second.is_complete
          and any("не поступил" in p for p in second.problems),
          str(second.problems))
    check("пропуск: упомянута команда",
          "Команда 2" in " ".join(second.problems),
          " ".join(second.problems))
    check("пропуск: портрет не полный", not portrait.is_complete)


def t_missing_methodology_reported():
    """Спектр прислал не все задекларированные методики."""
    col = make_collector([SpectrumDeclaration(spectrum_id=1, methodology_ids=[1, 2, 3])])
    col.submit_spectrum_result(make_spectrum(1, methodology_ids=[1, 2]),
                               team_id="Команда 1")
    portrait = col.build_portrait(make_session())
    problems = " ".join(portrait.spectra[0].problems)
    check("методики: нехватка замечена", "не хватает методик" in problems, problems[:80])
    check("методики: назван номер", "[3]" in problems, problems[:80])
    check("методики: спектр не завершён", not portrait.spectra[0].is_complete)


def t_undeclared_spectrum_reported():
    col = ResultsCollector()
    col.submit_spectrum_result(make_spectrum(9), team_id="Команда 9")
    portrait = col.build_portrait(make_session())
    check("лишний спектр: не молча проглочен",
          any("не был задекларирован" in p for p in portrait.problems),
          str(portrait.problems))
    check("лишний спектр: присутствует в отчёте",
          any(s.spectrum_id == 9 for s in portrait.spectra))


def t_full_portrait_complete():
    """Все 9 спектров с полными результатами → портрет полный."""
    col = ResultsCollector()
    for sid in range(1, 10):
        col.declare_spectrum(SpectrumDeclaration(spectrum_id=sid,
                                                 methodology_ids=[sid]))
    for sid in range(1, 10):
        col.submit_spectrum_result(
            make_spectrum(sid, methodology_ids=[sid], name=f"Спектр {sid}"),
            team_id=f"Команда {sid}")
    session = make_session()
    session.spectra_results = [make_spectrum(s, methodology_ids=[s])
                               for s in range(1, 10)]
    for s in session.spectra_results:
        for m in s.methodologies:
            session.all_answers.extend(m.answers)
    portrait = col.build_portrait(session)
    check("9 спектров: все в портрете", len(portrait.spectra) == 9,
          str(len(portrait.spectra)))
    check("9 спектров: порядок сохранился",
          [s.spectrum_id for s in portrait.spectra] == list(range(1, 10)))
    check("9 спектров: все завершены",
          all(s.is_complete for s in portrait.spectra))
    check("9 спектров: проблем нет", not portrait.problems, str(portrait.problems))
    check("9 спектров: портрет полный", portrait.is_complete)


def t_no_data_loss_no_duplicates():
    """Портрет не теряет и не дублирует ответы выбранных реализаций."""
    col = make_collector([SpectrumDeclaration(spectrum_id=1, methodology_ids=[1, 2])])
    col.submit_spectrum_result(make_spectrum(1, n_answers=6, complete=True),
                               team_id="Команда 1")
    col.submit_spectrum_result(make_spectrum(1, n_answers=3, complete=True),
                               team_id="Команда 2")
    portrait = col.build_portrait(make_session())
    answers = [a for m in portrait.spectra[0].methodologies for a in m.answers]
    ids = [a.question_id for a in answers]
    check("данные: ответы сохранены", len(ids) == 12, str(len(ids)))
    check("данные: без дублей", len(ids) == len(set(ids)), str(len(ids)))
    check("данные: все из выбранной команды",
          all(a.raw_value == "1" for a in answers))
    check("данные: шкалы на месте",
          sum(len(m.scales) for m in portrait.spectra[0].methodologies) == 2)


def t_methodology_result_update():
    """Уточнение по методике обновляет результат спектра того же team_id."""
    col = make_collector([SpectrumDeclaration(spectrum_id=1, methodology_ids=[1, 2])])
    col.submit_methodology_result(make_meth(1, n_answers=7), team_id="Команда 1")
    col.submit_methodology_result(make_meth(2, n_answers=3), team_id="Команда 1")
    impl = col.get_implementations("X")
    impls = col.get_implementations(1)
    check("уточнение: реализация создана", len(impls) == 1)
    check("уточнение: обе методики собраны",
          len(impls[0].spectrum_result.methodologies) == 2,
          str(len(impls[0].spectrum_result.methodologies)))


def t_criteria_validation():
    col = ResultsCollector(criteria=SelectionCriteria(min_correctness=2.0))
    portrait = col.build_portrait(make_session())
    check("критерии: некорректные параметры отмечены",
          any("min_correctness" in p for p in portrait.problems), str(portrait.problems))


def t_excel_export():
    """Результаты и портрет выгружаются в Excel и читаются обратно."""
    from openpyxl import load_workbook

    col = make_collector([SpectrumDeclaration(spectrum_id=1, methodology_ids=[1, 2])])
    col.submit_spectrum_result(make_spectrum(1, n_answers=5, complete=True),
                               team_id="Команда 1")
    col.submit_spectrum_result(make_spectrum(1, n_answers=3, complete=True),
                               team_id="Команда 2")
    session = make_session([make_spectrum(1, n_answers=5, complete=True)])
    portrait = col.build_portrait(session)

    with tempfile.TemporaryDirectory() as tmp:
        results_path = os.path.join(tmp, "results.xlsx")
        portrait_path = os.path.join(tmp, "portrait.xlsx")
        class QuestionBlock:
            """Минимальный блок с текстами вопросов для проверки выгрузки."""

            def get_methodology_ids(self):
                return [1, 2]

            def get_questions(self, mid):
                return [Question(
                    id=mid * 100 + i, methodology_id=mid, spectrum_id=1,
                    local_index=i, text=f"Текст вопроса {mid}-{i}",
                    answer_type=AnswerType.LIKERT_5,
                    options=["1", "2", "3", "4", "5"],
                ) for i in range(5)]

        simple = SimpleResultsCollector(results_path)
        simple.set_questions([QuestionBlock()])
        ok_results = simple.submit_session(session)
        ok_portrait = simple.export_portrait(portrait, portrait_path)
        check("экспорт: results.xlsx записан",
              ok_results and os.path.getsize(results_path) > 0,
              simple.get_last_error())
        check("экспорт: portrait.xlsx записан",
              ok_portrait and os.path.getsize(portrait_path) > 0,
              simple.get_last_error())

        wb = load_workbook(results_path, read_only=True, data_only=True)
        check("экспорт: листы результатов",
              wb.sheetnames == ["Сессия", "Методики", "Ответы", "Шкалы"],
              str(wb.sheetnames))
        answers = list(wb["Ответы"].values)
        expected_answers = sum(len(m.answers)
                               for spec in session.spectra_results
                               for m in spec.methodologies)
        check("экспорт: ответы сохранены",
              len(answers) == 1 + expected_answers, str(len(answers)))
        check("экспорт: текст вопроса рядом с ответом",
              len(answers) > 1 and answers[1][2] == "Текст вопроса 1-0",
              str(answers[1] if len(answers) > 1 else None))
        check("экспорт: балл за ответ сохранён",
              len(answers) > 1 and isinstance(answers[1][5], int),
              str(answers[1] if len(answers) > 1 else None))
        scales = list(wb["Шкалы"].values)
        check("экспорт: шкалы сохранены", len(scales) == 3, str(len(scales)))
        wb.close()

        wp = load_workbook(portrait_path, read_only=True, data_only=True)
        check("экспорт: листы портрета",
              wp.sheetnames == ["Портрет", "Спектры", "Методики", "Шкалы",
                                "Выводы", "Замечания"],
              str(wp.sheetnames))
        rows = list(wp["Портрет"].values)
        check("экспорт: ФИО в портрете без служебных ID",
              len(rows) == 2 and rows[1][0] == portrait.respondent_name
              and "ID сессии" not in rows[0], str(rows))
        spectra = list(wp["Спектры"].values)
        check("экспорт: спектр сохранён",
              len(spectra) == 2 and spectra[1][0], str(spectra))
        check("экспорт: шкалы портрета сохранены",
              len(list(wp["Шкалы"].values)) == 3, str(list(wp["Шкалы"].values)))
        conclusions = list(wp["Выводы"].values)
        check("экспорт: выводы на все шкалы",
              len(conclusions) == len(list(wp["Шкалы"].values))
              and all(len(row) == 9 for row in conclusions[1:]),
              str(len(conclusions)))
        wp.close()


def t_pair_selection_is_note_not_problem():
    """Выбор лучшей реализации из пары — штатная операция: попадает в
    примечания, а не в проблемы, и не ломает полноту портрета."""
    col = make_collector([SpectrumDeclaration(spectrum_id=1, methodology_ids=[1, 2])])
    col.submit_spectrum_result(make_spectrum(1, n_answers=5, complete=True),
                               team_id="Команда А")
    col.submit_spectrum_result(make_spectrum(1, n_answers=4, complete=True),
                               team_id="Команда Б")
    portrait = col.build_portrait(make_session())
    report = portrait.spectra[0]
    check("пара: выбор зафиксирован в примечаниях",
          any("Команда А" in n for n in report.notes), str(report.notes))
    check("пара: примечания не смешаны с проблемами",
          not any("выбрана" in p for p in report.problems), str(report.problems))
    check("пара: портрет полный", portrait.is_complete,
          f"problems={portrait.problems}")


def t_both_teams_fail_leaves_spectrum_incomplete():
    col = make_collector([SpectrumDeclaration(spectrum_id=1, methodology_ids=[1])])
    broken = make_spectrum(1)
    broken.methodologies = ["не результат"]
    col.submit_spectrum_result(broken, team_id="Сломанная 1")
    broken2 = make_spectrum(1)
    broken2.methodologies[0].block_failed = True
    broken2.methodologies[0].error_message = "сбой"
    broken2.is_complete = False
    ok = col.submit_spectrum_result(broken2, team_id="Сломанная 2")
    portrait = col.build_portrait(make_session())
    check("две сломанные: спектр не завершён",
          not portrait.spectra[0].is_complete)
    check("две сломанные: портрет не полный", not portrait.is_complete)


def main():
    print("=== SELFTEST «Сборщик результатов» (Этап 1) ===\n")
    for fn in [t_declare_and_receive, t_duplicate_spectrum_does_not_duplicate_data,
               t_two_teams_same_spectrum, t_pair_selection_is_note_not_problem,
               t_selection_prefers_correctness,
               t_selection_then_completeness, t_selection_is_deterministic,
               t_bad_format_does_not_lose_data, t_duplicate_answers_in_methodology,
               t_duplicate_scale_in_methodology, t_missing_spectrum_reported,
               t_missing_methodology_reported, t_undeclared_spectrum_reported,
               t_both_teams_fail_leaves_spectrum_incomplete,
               t_full_portrait_complete, t_no_data_loss_no_duplicates,
               t_methodology_result_update, t_criteria_validation,
               t_excel_export]:
        try:
            fn()
        except Exception as e:
            import traceback
            traceback.print_exc()
            check(f"{fn.__name__}: без исключений", False, repr(e))
        print()

    failed = [r for r in RESULTS if not r[1]]
    print(f"ИТОГ: {len(RESULTS) - len(failed)}/{len(RESULTS)} прошло, "
          f"{len(failed)} провалено")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
