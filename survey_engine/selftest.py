"""Обязательная проверка: полное прохождение, пустой и неверный ввод,
возврат, прерывание, ошибки блока.
Запуск: python -m survey_engine.selftest"""
import sys
from typing import List, Optional

from .contracts import (
    Question, Answer, AnswerType, QuestionDirection, ScaleResult,
    MethodologyResult, SpectrumResult, Respondent, SurveySession,
    NavigationAction, SurveyException
)
from .engine import SurveyEngine
from .interfaces import IThematicBlock, IResultsCollector, IUIHandler


class ScriptUI(IUIHandler):
    def __init__(self, answers=None, nav=None):
        self.answers = list(answers or [])
        self.i = 0
        self.nav = list(nav or [])
        self.n = 0
        self.skips = 0
        self.errors: List[str] = []
        self.shown: List[int] = []
        self.exhausted = 0
        # порядок событий: ("answer", значение) / ("nav", действие)
        self.events = []

    def show_welcome(self, m): pass
    def show_instruction(self, i): pass
    def show_progress(self, c, t, s): pass

    def show_question(self, q, c, t):
        self.shown.append(q.id)

    def show_error(self, e): self.errors.append(e)

    def get_answer(self, q):
        if self.i < len(self.answers):
            v = self.answers[self.i]
            self.i += 1
            self.events.append(("answer", v))
            return v
        self.exhausted += 1
        self.events.append(("answer", "x"))
        return "x"

    def show_spectrum_transition(self, a, b): pass
    def show_completion(self, m): pass
    def show_results(self, s): pass
    def show_portrait(self, p): pass

    def confirm_skip(self):
        self.skips += 1
        return True

    def get_navigation_action(self):
        if self.n < len(self.nav):
            v = self.nav[self.n]
            self.n += 1
        else:
            v = NavigationAction.NEXT
        self.events.append(("nav", v))
        return v


class MemoryCollector(IResultsCollector):
    def __init__(self):
        self.spectra: List[SpectrumResult] = []
        self.methodologies: List[MethodologyResult] = []
        self.sessions: List[SurveySession] = []

    def declare_spectrum(self, declaration):
        return True

    def submit_spectrum_result(self, result, team_id=None):
        self.spectra.append(result); return True

    def submit_methodology_result(self, result, team_id=None):
        self.methodologies.append(result); return True

    def submit_session(self, session):
        self.sessions.append(session); return True

    def get_session(self, session_id):
        return next((s for s in self.sessions if s.session_id == session_id), None)

    def get_all_sessions(self):
        return list(self.sessions)

    def get_last_error(self):
        return ""

    def build_portrait(self, session, criteria=None):
        return None


class ScriptBlock(IThematicBlock):
    """Блок с полным набором вопросов, задаваемым скриптом."""

    def __init__(self, spectrum_id=1, name="Спектр 1", methodologies=None,
                 answers_valid=("1", "2", "3", "4", "5"), base=1000,
                 score_error=None, questions_error=None):
        self._sid = spectrum_id
        self._name = name
        self._mids = methodologies or [1]
        self._valid = answers_valid
        self._base = base
        self._score_error = score_error
        self._questions_error = questions_error
        self._error = ""
        self._questions = {
            mid: [
                Question(
                    id=base + mid * 100 + i + 1,
                    methodology_id=mid, spectrum_id=spectrum_id,
                    local_index=i + 1, text=f"Вопрос {mid}.{i + 1}",
                    answer_type=AnswerType.LIKERT_5,
                    direction=QuestionDirection.DIRECT,
                    scoring_map={v: k + 1 for k, v in enumerate(self._valid)},
                    options=list(self._valid), scale_ids=[1],
                )
                for i in range(3)
            ]
            for mid in self._mids
        }

    def get_spectrum_id(self): return self._sid
    def get_spectrum_name(self): return self._name
    def get_methodology_ids(self): return list(self._mids)

    def get_questions(self, mid):
        if self._questions_error:
            self._set_error(self._questions_error)
            return []
        return self._questions.get(mid, [])

    def get_question(self, mid, idx):
        qs = self._questions.get(mid, [])
        if 1 <= idx <= len(qs):
            return qs[idx - 1]
        return None

    def get_question_count(self, mid):
        return len(self.get_questions(mid))

    def calculate_scores(self, mid, answers):
        if self._score_error:
            raise SurveyException(SurveyException.Code.SCORING_ERROR, self._score_error)
        total = sum(a.score for a in answers if not a.is_skipped)
        return [ScaleResult(1, "Шкала 1", mid, total, len(self._questions.get(mid, [])) * 5, "")]

    def interpret_scale(self, mid, sid, raw):
        return f"уровень={raw}"

    def validate_answer(self, mid, qid, a):
        return a in self._valid

    def get_answer_format_hint(self, mid, qid):
        return "/".join(self._valid)

    def get_last_error(self): return self._error
    def clear_error(self): self._error = ""
    def _set_error(self, e): self._error = e


RESULTS = []


def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond), detail))
    print(f"{'OK  ' if cond else 'FAIL'} {name}" + (f" :: {detail}" if detail else ""))


def run(block, answers, nav=None, order=None):
    ui = ScriptUI(answers, nav)
    col = MemoryCollector()
    engine = SurveyEngine(ui, col)
    engine.register_block(block)
    engine.set_spectrum_order(order or [block.get_spectrum_id()])
    session = engine.run_survey(Respondent(id="R", name="T"))
    return ui, col, session


def t_full_passage():
    block = ScriptBlock()
    ui, col, s = run(block, ["1", "2", "3"])
    check("полное прохождение: статус completed", s.status == "completed", s.status)
    check("полное прохождение: 1 спектр в сессии", len(s.spectra_results) == 1,
          str(len(s.spectra_results)))
    check("полное прохождение: спектр закрыт", s.spectra_results[0].is_complete)
    check("полное прохождение: методика в спектре",
          len(s.spectra_results[0].methodologies) == 1,
          str(len(s.spectra_results[0].methodologies)))
    check("полное прохождение: 3 ответа", len(s.all_answers) == 3, str(len(s.all_answers)))
    check("полное прохождение: баллы scaled correctly", col.methodologies[0].scales[0].raw_score == 6,
          str(col.methodologies[0].scales[0].raw_score))
    check("полное прохождение: интерпретация заполнена",
          bool(col.methodologies[0].scales[0].interpretation))
    check("полное прохождение: спектр передан сборщику", len(col.spectra) == 1)


def t_empty_answer_blocks_progress():
    """Требование заказчика: пустой ввод не считается выбором варианта —
    вопрос задаётся снова, без подтверждения пропуска."""
    block = ScriptBlock()
    # Одна пустая попытка на вопрос 1: движок переспрашивает, затем принимает ответ.
    ui, col, s = run(block, ["", "1", "2", "3"])
    check("пустой ввод: вопрос показан повторно", len(ui.shown) == 3, str(len(ui.shown)))
    check("пустой ввод: подсказка формата показана",
          any("Пустой" in e for e in ui.errors), str(ui.errors[:2]))
    check("пустой ввод: пропусков нет",
          all(not a.is_skipped for a in s.all_answers),
          str([a.is_skipped for a in s.all_answers]))
    check("пустой ввод: 3 ответа собрано", len(s.all_answers) == 3, str(len(s.all_answers)))
    check("пустой ввод: статус completed", s.status == "completed", s.status)
    check("пустой ввод: баллы только за ответы", col.methodologies[0].scales[0].raw_score == 6,
          str(col.methodologies[0].scales[0].raw_score))


def t_no_skip_command():
    """Требование: «продолжить» доступно только после ответа.

    Буква `s` — не команда пропуска, а обычный неверный ответ: вопрос
    переспрашивается, `is_skipped` не выставляется.
    """
    block = ScriptBlock()
    ui, col, s = run(block, ["s", "1", "2", "3"])
    check("пропуск: команды `s` нет — ввод отклонён",
          any("Неверный ответ" in e for e in ui.errors), str(ui.errors[:1]))
    check("пропуск: is_skipped не выставляется",
          all(not a.is_skipped for a in s.all_answers),
          str([a.is_skipped for a in s.all_answers]))
    check("пропуск: подтверждение не запрашивалось", ui.skips == 0,
          str(ui.skips))
    check("пропуск: опрос завершён после ответов", s.status == "completed",
          s.status)
    check("пропуск: 3 принятых ответа", len(s.all_answers) == 3,
          str(len(s.all_answers)))


def t_nav_only_after_valid_answer():
    """Требование: «продолжить» доступно только после введённого ответа.

    Проверяем по журналу событий: перед каждой навигацией был принятый
    ответ, а пустой/неверный ввод навигацию не открывает. Вопросы идут
    строго последовательно (1 → 2 → 3).
    """
    block = ScriptBlock()
    ui, col, s = run(block, ["", "x", "1", "2", "3"])
    kinds = [e[0] for e in ui.events]
    check("навигация: первое событие — ввод ответа", kinds[0] == "answer",
          str(kinds[:3]))
    nav_ok = True
    for i, event in enumerate(ui.events):
        if event[0] != "nav":
            continue
        if i == 0 or ui.events[i - 1][0] != "answer":
            nav_ok = False
        elif ui.events[i - 1][1] not in ("1", "2", "3"):
            nav_ok = False
    check("навигация: переход только после принятого ответа", nav_ok,
          str(ui.events))
    check("навигация: переходов ровно по числу вопросов",
          kinds.count("nav") == 3, str(kinds.count("nav")))
    check("навигация: порядок вопросов последовательный",
          ui.shown == [block.get_question(1, i).id for i in (1, 2, 3)],
          str(ui.shown))
    check("навигация: пустой и неверный ввод не дают перехода",
          sum(1 for e in ui.events if e[0] == "answer") == 5,
          str([e for e in ui.events if e[0] == "answer"]))
    check("навигация: баллы только за принятые ответы",
          col.methodologies[0].scales[0].raw_score == 6,
          str(col.methodologies[0].scales[0].raw_score))


def t_back_resubmits_correct_methodologies():
    """Неограниченный возврат: после возврата через границу методик
    сборщик получает каждую методику ровно один раз и с верными ответами."""
    block = ScriptBlock(spectrum_id=4, name="Спектр 4",
                        methodologies=[6, 7], base=6000)
    nav = [NavigationAction.NEXT] * 3 + [NavigationAction.PREVIOUS] + \
          [NavigationAction.NEXT] * 5
    ui, col, s = run(block, ["1", "2", "3", "5", "4", "5", "1", "2", "3"], nav)
    mids = [m.methodology_id for m in col.methodologies]
    check("возврат: сборщик получил обе методики по одному разу",
          mids == [6, 7], str(mids))
    if mids == [6, 7]:
        check("возврат: перезаписанный ответ учтён в методике 6",
              col.methodologies[0].answers[2].raw_value == "4",
              str([a.raw_value for a in col.methodologies[0].answers]))
    else:
        check("возврат: перезаписанный ответ учтён в методике 6", False, str(mids))
    check("возврат: статус completed", s.status == "completed", s.status)


def t_back():
    block = ScriptBlock()
    # q1→"1" NEXT, q2→"2" PREVIOUS(возврат), q1→"3" NEXT, q2→"4" NEXT, q3→"5" NEXT
    nav = [NavigationAction.NEXT, NavigationAction.PREVIOUS, NavigationAction.NEXT,
           NavigationAction.NEXT, NavigationAction.NEXT]
    ui, col, s = run(block, ["1", "2", "3", "4", "5"], nav)
    check("назад: последовательность вопросов", ui.shown == [block.get_question(1, 1).id,
                                                           block.get_question(1, 2).id,
                                                           block.get_question(1, 1).id,
                                                           block.get_question(1, 2).id,
                                                           block.get_question(1, 3).id],
          str(ui.shown))
    check("назад: статус completed", s.status == "completed", s.status)
    check("назад: ответов без дублей", len(s.all_answers) == 3, str(len(s.all_answers)))
    check("назад: ответ на q1 перезаписан", s.all_answers[0].raw_value == "3",
          s.all_answers[0].raw_value)
    check("назад: баллы 3+4+5", col.methodologies[0].scales[0].raw_score == 12,
          str(col.methodologies[0].scales[0].raw_score))


def t_back_at_first_question():
    block = ScriptBlock()
    nav = [NavigationAction.PREVIOUS] + [NavigationAction.NEXT] * 5
    ui, col, s = run(block, ["1", "1", "2", "3"], nav)
    check("назад на первом вопросе: сообщение об ошибке",
          any("назад" in e.lower() for e in ui.errors), str(ui.errors[:1]))
    check("назад на первом вопросе: вопросы не зациклены", len(ui.shown) == 4, str(len(ui.shown)))
    check("назад на первом вопросе: 3 ответа", len(s.all_answers) == 3,
          str(len(s.all_answers)))
    check("назад на первом вопросе: баллы 1+2+3",
          col.methodologies[0].scales[0].raw_score == 6,
          str(col.methodologies[0].scales[0].raw_score))
    check("назад на первом вопросе: статус completed", s.status == "completed", s.status)


def t_back_across_methodologies():
    """Возврат со второго вопроса методики 2 на последний вопрос методики 1."""
    block = ScriptBlock(spectrum_id=4, name="Спектр 4",
                        methodologies=[6, 7], base=6000)
    q1 = block.get_question(6, 1)
    q2 = block.get_question(6, 2)
    q3 = block.get_question(6, 3)
    q4 = block.get_question(7, 1)
    q5 = block.get_question(7, 2)
    q6 = block.get_question(7, 3)
    # q1,q2,q3 (метод. 6) → q4 (метод. 7) → BACK → q3 → NEXT ×3 (q4,q5,q6)
    nav = [NavigationAction.NEXT] * 3 + [NavigationAction.PREVIOUS,
                                         NavigationAction.NEXT, NavigationAction.NEXT,
                                         NavigationAction.NEXT, NavigationAction.NEXT]
    ui, col, s = run(block, ["1", "2", "3", "4", "5", "1", "2", "3", "4"], nav)
    check("возврат между методиками: порядок вопросов",
          ui.shown == [q1.id, q2.id, q3.id, q4.id, q3.id, q4.id, q5.id, q6.id],
          str(ui.shown))
    check("возврат между методиками: 6 ответов (без дублей)",
          len(s.all_answers) == 6, str(len(s.all_answers)))
    check("возврат между методиками: обе методики в спектре",
          len(s.spectra_results[0].methodologies) == 2,
          str(len(s.spectra_results[0].methodologies)))
    check("возврат между методиками: ответ q3 перезапрошен",
          [a.raw_value for a in s.all_answers][2] == "5",
          str([a.raw_value for a in s.all_answers]))
    check("возврат между методиками: статус completed", s.status == "completed", s.status)


def t_back_across_spectra():
    """Возврат с первого вопроса спектра 2 на последний вопрос спектра 1."""
    b1 = ScriptBlock(spectrum_id=1, name="Спектр 1", methodologies=[1], base=1000)
    b2 = ScriptBlock(spectrum_id=2, name="Спектр 2", methodologies=[2], base=2000)
    q3 = b1.get_question(1, 3)
    q4 = b2.get_question(2, 1)
    q5 = b2.get_question(2, 2)
    q6 = b2.get_question(2, 3)
    nav = [NavigationAction.NEXT] * 3 + [NavigationAction.PREVIOUS,
                                         NavigationAction.NEXT, NavigationAction.NEXT,
                                         NavigationAction.NEXT, NavigationAction.NEXT]
    ui = ScriptUI(["1", "2", "3", "4", "5", "1", "2", "3"], nav)
    col = MemoryCollector()
    eng = SurveyEngine(ui, col)
    eng.register_block(b1)
    eng.register_block(b2)
    eng.set_spectrum_order([1, 2])
    s = eng.run_survey(Respondent(id="R", name="T"))
    check("возврат между спектрами: порядок вопросов",
          ui.shown == [b1.get_question(1, 1).id, b1.get_question(1, 2).id, q3.id,
                       q4.id, q3.id, q4.id, q5.id, q6.id], str(ui.shown))
    check("возврат между спектрами: 6 ответов", len(s.all_answers) == 6,
          str(len(s.all_answers)))
    check("возврат между спектрами: оба спектра", len(s.spectra_results) == 2,
          str(len(s.spectra_results)))
    check("возврат между спектрами: ответ q3 перезапрошен",
          [a.raw_value for a in s.all_answers][2] == "5",
          str([a.raw_value for a in s.all_answers]))
    check("возврат между спектрами: спектр 1 сохранён с ответами",
          len(s.spectra_results[0].methodologies[0].answers) == 3,
          str(len(s.spectra_results[0].methodologies[0].answers)))
    check("возврат между спектрами: статус completed", s.status == "completed", s.status)


def t_invalid_answer_loop():
    block = ScriptBlock(answers_valid=("1", "2", "3", "4", "5"))
    ui, col, s = run(block, ["bad", "bad", "bad", "bad", "bad", "bad", "1", "2", "3"])
    check("невалидный ввод: не зацикливается", ui.exhausted > 0 or len(ui.shown) == 3,
          f"exhausted={ui.exhausted} shown={len(ui.shown)}")
    check("невалидный ввод: сообщение показано", len(ui.errors) >= 5, str(len(ui.errors)))
    check("невалидный ввод: статус error", s.status == "error", s.status)
    check("невалидный ввод: время завершения после последнего ответа",
          s.completed_at is not None and s.completed_at >= s.all_answers[-1].timestamp,
          f"completed_at={s.completed_at}, last_answer={s.all_answers[-1].timestamp}")


def t_quit():
    block = ScriptBlock()
    nav = [NavigationAction.NEXT, NavigationAction.QUIT]
    ui, col, s = run(block, ["1", "2", "3"], nav)
    check("выход: статус interrupted", s.status == "interrupted", s.status)
    check("выход: 2 ответа сохранено", len(s.all_answers) == 2, str(len(s.all_answers)))
    check("выход: спектр не завершён", not s.spectra_results[0].is_complete)


def t_block_error_scoring():
    block = ScriptBlock(score_error="сбой подсчёта")
    ui, col, s = run(block, ["1", "2", "3"])
    check("сбой блока: сессия не оборвана", s.status == "completed", s.status)
    check("сбой блока: спектр в сессии", len(s.spectra_results) == 1)
    check("сбой блока: спектр не завершён", not s.spectra_results[0].is_complete)
    check("сбой блока: ответы сохранены", len(s.all_answers) == 3, str(len(s.all_answers)))
    check("сбой блока: ошибка в методике",
          bool(s.spectra_results[0].methodologies[0].error_message),
          s.spectra_results[0].methodologies[0].error_message)


def t_block_missing_question():
    class Broken(ScriptBlock):
        def get_question(self, mid, idx):
            return None if idx == 2 else super().get_question(mid, idx)
    ui, col, s = run(Broken(), ["1", "2", "3"])
    check("блок не отдаёт вопрос: сессия в error", s.status == "error", s.status)
    check("блок не отдаёт вопрос: спектр сохранён", len(s.spectra_results) == 1)
    check("блок не отдаёт вопрос: ошибка показана", bool(ui.errors), str(ui.errors[:1]))


def t_multi_methodology():
    block = ScriptBlock(spectrum_id=4, name="Спектр 4",
                        methodologies=[6, 7], base=6000)
    ui, col, s = run(block, ["1", "2", "3", "4", "5", "1"])
    meths = s.spectra_results[0].methodologies
    check("две методики: обе в спектре", len(meths) == 2, str(len(meths)))
    check("две методики: обе в сборщике", len(col.methodologies) == 2, str(len(col.methodologies)))
    check("две методики: 6 ответов", len(s.all_answers) == 6, str(len(s.all_answers)))
    check("две методики: обе завершены",
          all(m.is_complete for m in meths), str([m.is_complete for m in meths]))
    check("две методики: спектр завершён", s.spectra_results[0].is_complete)


def t_multi_spectrum():
    b1 = ScriptBlock(spectrum_id=1, name="Спектр 1", methodologies=[1], base=1000)
    b2 = ScriptBlock(spectrum_id=2, name="Спектр 2", methodologies=[2], base=2000)
    ui = ScriptUI(["1", "2", "3", "4", "5", "1"])
    col = MemoryCollector()
    eng = SurveyEngine(ui, col)
    eng.register_block(b1)
    eng.register_block(b2)
    eng.set_spectrum_order([1, 2])
    s = eng.run_survey(Respondent(id="R", name="T"))
    check("два спектра: оба в сессии", len(s.spectra_results) == 2,
          str(len(s.spectra_results)))
    check("два спектра: порядок сохранён",
          [x.spectrum_id for x in s.spectra_results] == [1, 2],
          str([x.spectrum_id for x in s.spectra_results]))
    check("два спектра: 6 ответов", len(s.all_answers) == 6, str(len(s.all_answers)))
    check("два спектра: оба переданы сборщику", len(col.spectra) == 2, str(len(col.spectra)))
    check("два спектра: все завершены",
          all(sp.is_complete for sp in s.spectra_results))


def t_missing_spectrum():
    b1 = ScriptBlock(spectrum_id=1, name="Спектр 1", methodologies=[1], base=1000)
    ui = ScriptUI(["1", "2", "3"])
    col = MemoryCollector()
    eng = SurveyEngine(ui, col)
    eng.register_block(b1)
    eng.set_spectrum_order([1, 2])  # спектр 2 не зарегистрирован
    s = eng.run_survey(Respondent(id="R", name="T"))
    check("незарегистрированный спектр: статус error", s.status == "error", s.status)
    check("незарегистрированный спектр: ошибка показана", bool(ui.errors), str(ui.errors[:1]))


def t_scoring_key_equality():
    """Оценка ключа: сумма баллов = сумма значений scoring_map по ответам."""
    block = ScriptBlock()
    _, col, s = run(block, ["1", "1", "1"])
    expected = 3 * 1
    check("ключ: сумма баллов совпадает с ключом",
          col.methodologies[0].scales[0].raw_score == expected,
          str(col.methodologies[0].scales[0].raw_score))


def t_console_input_prompt():
    """Консоль: приглашение печатается при каждой попытке ввода, а очистка
    экрана не съедает уже введённые символы.

    Дефект был в том, что `os.system('cls')` запускал отдельный консольный
    процесс, который забирал буфер ввода (респондент видел «Пустой ответ»),
    и приглашение `> ` после ошибки не печаталось заново.
    """
    import io
    import os as _os
    from contextlib import redirect_stdout
    from unittest.mock import patch

    from ._testing.console_ui import ConsoleUIHandler

    ui = ConsoleUIHandler(colored=False)

    # 1. Приглашение печатается при каждом вызове get_answer.
    buf = io.StringIO()
    with patch("builtins.input", side_effect=["  Да  ", ""]):
        with redirect_stdout(buf):
            first = ui.get_answer(ScriptBlock().get_question(1, 1))
            second = ui.get_answer(ScriptBlock().get_question(1, 1))
    out = buf.getvalue()
    check("консоль: приглашение печатается при каждой попытке",
          out.count("\n> ") == 2, f"подсказок: {out.count(chr(10) + '> ')}")
    check("консоль: ответ приводится к нижнему регистру и обрезается",
          first == "да", repr(first))
    check("консоль: недоступный ввод даёт пустую строку", second == "", repr(second))

    # Свободный текст M15 сохраняется дословно, включая регистр.
    text_question = Question(
        id=15001, methodology_id=15, spectrum_id=8, local_index=1,
        text="Обоснование", answer_type=AnswerType.LIKERT_5_META,
    )
    with patch("builtins.input", side_effect=["  Нет, я не знаю  "]):
        with redirect_stdout(io.StringIO()):
            text_answer = ui.get_answer(text_question)
    check("консоль: свободный текст сохраняется дословно",
          text_answer == "Нет, я не знаю", repr(text_answer))

    # 2. Очистка экрана не запускает внешний процесс (`cls`).
    called = []

    def fake_system(cmd):
        called.append(cmd)
        return 0

    buf = io.StringIO()
    with patch.object(_os, "system", fake_system):
        with redirect_stdout(buf):
            ui._clear_screen()
    check("консоль: очистка экрана не вызывает os.system (cls)",
          not called, str(called))


def t_console_group_format():
    """Номер группы принимается только в формате «ИС-25-21С»."""
    import io
    from contextlib import redirect_stdout
    from unittest.mock import patch

    from ._testing.console_ui import ConsoleUIHandler, is_valid_group

    check("группа: эталон проходит проверку", is_valid_group("ИС-25-21С"))
    check("группа: регистр нормализуется", is_valid_group("ис-25-21с"))
    check("группа: неверные форматы отклоняются",
          not any(is_valid_group(v) for v in
                  ["ПС-41", "ИС25-21С", "ИС-25-21", "ИС-25-21C", "ИС-25-211С"]))

    ui = ConsoleUIHandler(colored=False)
    buf = io.StringIO()
    with patch("builtins.input", side_effect=["ерунда", "ПС-41", "  ис-25-21с  "]):
        with redirect_stdout(buf):
            group = ui.get_respondent_group()
    out = buf.getvalue()
    check("группа: после ошибок запрошено корректное значение",
          group == "ИС-25-21С", repr(group))
    check("группа: показано пояснение формата", "формат ИС-25-21С" in out)

    with patch("builtins.input", side_effect=[""]):
        with redirect_stdout(io.StringIO()):
            group = ui.get_respondent_group("ИС-25-21С")
    check("группа: пустой ввод берёт значение по умолчанию",
          group == "ИС-25-21С", repr(group))


def main():
    print("=== SELFTEST Этапа 1 ===\n")
    for fn in [t_full_passage, t_empty_answer_blocks_progress,
               t_nav_only_after_valid_answer, t_back_resubmits_correct_methodologies,
               t_no_skip_command, t_back,
               t_back_at_first_question, t_back_across_methodologies,
               t_back_across_spectra, t_invalid_answer_loop, t_quit,
               t_block_error_scoring, t_block_missing_question,
               t_multi_methodology, t_multi_spectrum, t_missing_spectrum,
               t_scoring_key_equality, t_console_input_prompt,
                t_console_group_format]:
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
