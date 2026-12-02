"""Сборщик результатов (Этап 1, второй модуль).

Принимает результаты от тематических блоков (каждый спектр может прислать
пару реализаций от двух команд), проверяет их целостность, выбирает лучшую
реализацию по согласованным критериям и формирует сводный «Портрет личности».

Инварианты:
    * все задекларированные спектры присутствуют в портрете ровно один раз;
    * данные не теряются и не дублируются: приём идемпотентен по
      (spectrum_id, team_id, methodology_id);
    * результат в неверном формате не роняет сборщик, а фиксируется
      в `spectrum.problems` и в `portrait.problems`;
    * выбор лучшей реализации детерминирован и объясним в отчёте.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from .contracts import (
    Answer, MethodologyResult, ScaleResult, SpectrumResult, SurveySession,
    SpectrumDeclaration, SelectionCriteria, PersonalityPortrait, SpectrumReport,
    Question
)
from .interfaces import IResultsCollector, IThematicBlock
from .exceptions import SurveyException
from .formatting import human_datetime, human_group, status_label
from .methodology_blocks.factory import match_score


@dataclass
class _Implementation:
    """Присланная реализация одного спектра одной командой."""
    team_id: str
    spectrum_result: SpectrumResult

    # Нормализованные метрики для сравнения (заполняются при приёме).
    methodologies_expected: int = 0
    methodologies_received: int = 0
    answers_received: int = 0
    answers_expected: int = 0
    blocked: bool = False          # формат нарушен / результат невалиден
    format_problems: List[str] = field(default_factory=list)

    @property
    def completeness(self) -> float:
        if self.answers_expected <= 0:
            return 1.0 if self.answers_received else 0.0
        return min(1.0, self.answers_received / self.answers_expected)

    @property
    def methodology_coverage(self) -> float:
        if self.methodologies_expected <= 0:
            return 1.0 if self.methodologies_received else 0.0
        return min(1.0, self.methodologies_received / self.methodologies_expected)


class ResultsCollector(IResultsCollector):
    """Реализация «Сборщика результатов».

    Параметр `team_id` задаётся вызывающей стороной (движок присылает свой).
    Если `team_id` не указан, реализация считается безымянной
    (`team_id = "default"`), чтобы её можно было принять и сравнить.
    """

    def __init__(self, export_path: Optional[str] = None,
                 criteria: Optional[SelectionCriteria] = None):
        self.export_path = export_path
        self.criteria = criteria or SelectionCriteria()
        self.sessions: Dict[str, SurveySession] = {}
        self.last_error = ""

        # spectrum_id -> team_id -> реализация
        self._implementations: Dict[int, Dict[str, _Implementation]] = {}
        # spectrum_id -> декларация ожидаемого
        self._declarations: Dict[int, SpectrumDeclaration] = {}
        # Результаты, не привязанные ни к одному задекларированному спектру.
        self._orphans: List[Tuple[str, SpectrumResult]] = []
        # Момент прихода результатов по (spectrum, team) — для критерия
        # скорости. Заполняется в порядке поступления.
        self._arrival_seq: Dict[Tuple[int, str], int] = {}
        self._arrival_counter = 0
        self._last_arrival: Dict[Tuple[int, str], int] = {}
        self._first_arrival: Dict[Tuple[int, str], int] = {}

    # ------------------------------------------------------------- приём

    def declare_spectrum(self, declaration: SpectrumDeclaration) -> bool:
        if declaration.spectrum_id in self._declarations:
            self._set_error(f"Спектр {declaration.spectrum_id} уже задекларирован")
            return False
        self._declarations[declaration.spectrum_id] = declaration
        return True

    def submit_spectrum_result(self, result: SpectrumResult,
                               team_id: Optional[str] = None) -> bool:
        problems = self._validate_spectrum(result)
        if problems:
            # Неверный формат: результат сохраняется как отклонённая
            # реализация, чтобы портрет показал, кто прислал и почему нет.
            self._record_rejected(result, team_id, problems)
            self._set_error("; ".join(problems))
            return False

        self._accept(result, team_id)
        return True

    def _record_rejected(self, result, team_id: Optional[str],
                         problems: List[str]) -> None:
        """Сохраняет результат с нарушенным форматом как отклонённую
        реализацию, чтобы портрет показал, кто прислал и почему."""
        if not isinstance(result, SpectrumResult):
            # Совсем не результат — зарегистрировать нечего.
            return
        impl = self._ensure_implementation(result.spectrum_id, team_id)
        impl.blocked = True
        impl.format_problems = list(problems)
        if result.spectrum_name:
            impl.spectrum_result.spectrum_name = result.spectrum_name
        if isinstance(result.methodologies, list):
            impl.spectrum_result.methodologies = result.methodologies
        self._refresh_metrics(impl)

    def submit_methodology_result(self, result: MethodologyResult,
                                  team_id: Optional[str] = None) -> bool:
        """Методика приходит уточнением к спектру: если реализация спектра
        ещё не зарегистрирована, она создаётся из методики."""
        problems = self._validate_methodology(result)
        if problems:
            self._set_error("; ".join(problems))
            return False

        spectrum_id = self._spectrum_of_methodology(result.methodology_id)
        impl = self._ensure_implementation(spectrum_id, team_id)
        spec = impl.spectrum_result

        replaced = False
        for i, existing in enumerate(spec.methodologies):
            if existing.methodology_id == result.methodology_id:
                spec.methodologies[i] = result
                replaced = True
                break
        if not replaced:
            spec.methodologies.append(result)

        self._refresh_metrics(impl)
        return True

    def _spectrum_of_methodology(self, methodology_id: int) -> int:
        """Спектр, которому принадлежит методика: по декларациям, иначе
        по уже присланным реализациям, иначе — сам номер методики."""
        for decl in self._declarations.values():
            if methodology_id in decl.methodology_ids:
                return decl.spectrum_id
        for spectrum_id, impl_map in self._implementations.items():
            for impl in impl_map.values():
                for meth in impl.spectrum_result.methodologies:
                    if meth.methodology_id == methodology_id:
                        return spectrum_id
        return methodology_id

    def submit_session(self, session: SurveySession) -> bool:
        self.sessions[session.session_id] = session
        return True

    # ------------------------------------------------------------ чтение

    def get_session(self, session_id: str) -> Optional[SurveySession]:
        return self.sessions.get(session_id)

    def get_all_sessions(self) -> List[SurveySession]:
        return list(self.sessions.values())

    def get_last_error(self) -> str:
        return self.last_error

    def get_implementations(self, spectrum_id: int) -> List[_Implementation]:
        return list(self._implementations.get(spectrum_id, {}).values())

    # --------------------------------------------------------- портрет

    def build_portrait(self, session: SurveySession,
                       criteria: Optional[SelectionCriteria] = None) -> PersonalityPortrait:
        criteria = criteria or self.criteria
        problems: List[str] = list(criteria.validate())

        portrait = PersonalityPortrait(
            session_id=session.session_id,
            respondent_name=session.respondent.name,
            respondent_id=session.respondent.id,
            started_at=session.started_at,
            completed_at=session.completed_at,
            total_questions=self._expected_questions(session),
            total_answers=len(session.all_answers),
        )

        spectra_ids = self._expected_spectra(session, problems)
        portrait.problems = problems

        for spectrum_id in spectra_ids:
            report = self._build_spectrum_report(session, spectrum_id, criteria)
            portrait.spectra.append(report)
            portrait.problems.extend(report.problems)
            portrait.notes.extend(report.notes)

        portrait.is_complete = bool(spectra_ids) and all(
            s.is_complete for s in portrait.spectra) and not portrait.problems

        self.last_error = "; ".join(problems) if problems else ""
        return portrait

    def _expected_spectra(self, session: SurveySession,
                          problems: List[str]) -> List[int]:
        """Спектры, обязанные быть в портрете: задекларированные, затем
        присланные. Дубли и пропуски фиксируются как проблемы."""
        ordered: List[int] = []
        seen = set()

        for decl in sorted(self._declarations.values(), key=lambda d: d.spectrum_id):
            if decl.spectrum_id not in seen:
                seen.add(decl.spectrum_id)
                ordered.append(decl.spectrum_id)

        for spectrum_id in sorted(self._implementations):
            if spectrum_id not in seen:
                seen.add(spectrum_id)
                ordered.append(spectrum_id)
                problems.append(
                    f"Спектр {spectrum_id} не был задекларирован, "
                    f"но прислал результат")

        return ordered

    def _expected_questions(self, session: SurveySession) -> int:
        """Число вопросов, которые должны быть отвечены: по декларациям
        спектров либо по присланным результатам."""
        decl = self._declarations
        if decl:
            # Берём максимум по спектру: декларация может быть неполной.
            total = 0
            for d in decl.values():
                total += self._count_questions(d.spectrum_id)
            if total:
                return total
        total = 0
        for impl_map in self._implementations.values():
            for impl in impl_map.values():
                total = max(total, impl.answers_expected)
        return total

    def _count_questions(self, spectrum_id: int) -> int:
        best = 0
        for impl in self._implementations.get(spectrum_id, {}).values():
            best = max(best, impl.answers_expected)
        if best:
            return best
        d = self._declarations.get(spectrum_id)
        if d is not None:
            return sum(self._methodology_question_count(mid) for mid in d.methodology_ids)
        return 0

    def _methodology_question_count(self, methodology_id: int) -> int:
        """Число вопросов методики — максимум по всем известным реализациям:
        одинаковая мера для корректного сравнения команд."""
        best = 0
        for impl_map in self._implementations.values():
            for impl in impl_map.values():
                for meth in impl.spectrum_result.methodologies:
                    if isinstance(meth, MethodologyResult) and \
                            meth.methodology_id == methodology_id:
                        best = max(best, len(meth.answers),
                                   self._questions_in(meth))
        return best

    @staticmethod
    def _questions_in(meth: MethodologyResult) -> int:
        """Вопросов в методике: считаем по уникальным question_id ответов."""
        return len({a.question_id for a in meth.answers})

    def _build_spectrum_report(self, session: SurveySession, spectrum_id: int,
                               criteria: SelectionCriteria) -> SpectrumReport:
        decl = self._declarations.get(spectrum_id)
        implementations = list(self._implementations.get(spectrum_id, {}).values())

        # Метрики пересчитываются для всех реализаций спектра сразу: ожидаемое
        # число вопросов зависит от всех присланных реализаций, и оно должно
        # быть единым для корректного сравнения команд.
        for impl in implementations:
            self._refresh_metrics(impl)

        name = self._spectrum_name(session, spectrum_id, implementations)
        report = SpectrumReport(spectrum_id=spectrum_id, spectrum_name=name)

        if not implementations:
            report.problems.append(
                f"Спектр {spectrum_id}: результат не поступил" +
                (f" (команда {decl.team_id})" if decl and decl.team_id else ""))
            return report

        eligible = [i for i in implementations if not i.blocked]
        for impl in implementations:
            if impl.blocked:
                report.rejected_team_ids.append(impl.team_id)
                report.problems.append(
                    f"Спектр {spectrum_id}, команда {impl.team_id}: "
                    f"результат в неверном формате — {'; '.join(impl.format_problems)}")

        if not eligible:
            report.problems.append(
                f"Спектр {spectrum_id}: нет допустимых реализаций из "
                f"{len(implementations)} присланных")
            return report

        scored = [(self._score(impl, criteria), impl) for impl in eligible]
        scored.sort(key=lambda pair: pair[0], reverse=True)
        best_score, best = scored[0]

        if best.spectrum_result.is_complete is False and \
                best.completeness < criteria.min_completeness:
            report.problems.append(
                f"Спектр {spectrum_id}: лучшая реализация команты "
                f"{best.team_id} неполна ({best.answers_received}/"
                f"{best.answers_expected})")

        report.chosen_team_id = best.team_id
        report.rejected_team_ids.extend(
            impl.team_id for impl in eligible if impl.team_id != best.team_id)
        report.methodologies = list(best.spectrum_result.methodologies)
        report.is_complete = best.spectrum_result.is_complete and \
            not self._methodology_problems(report)

        if len(eligible) > 1:
            # Выбор лучшей реализации — штатная операция, не проблема.
            report.notes.append(
                f"Из {len(eligible)} реализаций выбрана команда "
                f"{best.team_id} (score={best_score:.2f}); отклонены: "
                f"{', '.join(impl.team_id for impl in eligible
                             if impl.team_id != best.team_id)}")

        if decl is not None:
            expected = set(decl.methodology_ids)
            received = {m.methodology_id for m in report.methodologies}
            missing = sorted(expected - received)
            if missing:
                report.is_complete = False
                report.problems.append(
                    f"Спектр {spectrum_id}: не хватает методик "
                    f"{missing} из задекларированных {sorted(expected)}")

        for meth in report.methodologies:
            if not meth.is_complete:
                report.problems.append(
                    f"Спектр {spectrum_id}, методика {meth.methodology_id} "
                    f"не завершена: {meth.error_message or 'нет данных'}")
            if meth.block_failed:
                report.problems.append(
                    f"Спектр {spectrum_id}, методика {meth.methodology_id}: "
                    f"сбой блока — {meth.error_message}")

        return report

    def _methodology_problems(self, report: SpectrumReport) -> List[str]:
        return [p for p in report.problems if "не завершена" in p or "сбой" in p]

    def _spectrum_name(self, session: SurveySession, spectrum_id: int,
                       implementations: List[_Implementation]) -> str:
        if implementations:
            return implementations[0].spectrum_result.spectrum_name
        for spec in session.spectra_results:
            if spec.spectrum_id == spectrum_id:
                return spec.spectrum_name
        return f"Спектр {spectrum_id}"

    # ------------------------------------------------------- сравнение

    def _score(self, impl: _Implementation, criteria: SelectionCriteria) -> float:
        """Взвешенная оценка реализации. Больше — лучше.

        Корректность: 1.0 если нет нарушенных инвариантов формата и все
        методики завершены, иначе — по доле корректных методик.
        Полнота: доля отвеченных вопросов.
        Скорость: относительная (первая приславшая реализация получает
        максимальную оценку).
        """
        correctness = self._correctness(impl)
        completeness = impl.completeness
        speed = self._speed(impl)

        total_w = criteria.correctness_weight + criteria.completeness_weight + \
            criteria.speed_weight
        if total_w <= 0:
            return 0.0

        return (
            criteria.correctness_weight * correctness +
            criteria.completeness_weight * completeness +
            criteria.speed_weight * speed
        ) / total_w

    def _correctness(self, impl: _Implementation) -> float:
        if impl.format_problems:
            return 0.0
        methods = impl.spectrum_result.methodologies
        if not methods:
            return 0.0
        good = sum(1 for m in methods if m.is_complete and not m.block_failed)
        return good / len(methods)

    def _speed(self, impl: _Implementation) -> float:
        """Нормализованная скорость: 1.0 у самой ранней реализации спектра."""
        key = (impl.spectrum_result.spectrum_id, impl.team_id)
        first = self._first_arrival.get(key)
        if first is None:
            return 1.0
        last = self._last_arrival.get(key, first)
        if last <= first:
            return 1.0
        elapsed = self._arrival_seq.get(key, 0) - first
        window = max(1, last - first)
        return max(0.0, 1.0 - elapsed / window)

    # -------------------------------------------------------- внутреннее

    def _ensure_implementation(self, spectrum_id: int,
                               team_id: Optional[str]) -> _Implementation:
        tid = team_id or "default"
        impl_map = self._implementations.setdefault(spectrum_id, {})
        if tid not in impl_map:
            decl = self._declarations.get(spectrum_id)
            impl_map[tid] = _Implementation(
                team_id=tid,
                spectrum_result=SpectrumResult(
                    spectrum_id=spectrum_id,
                    spectrum_name=decl.spectrum_name if decl and hasattr(
                        decl, "spectrum_name") else f"Спектр {spectrum_id}",
                    is_complete=False,
                ),
            )
        impl = impl_map[tid]
        self._note_arrival(spectrum_id, tid)
        return impl

    def _accept(self, result: SpectrumResult, team_id: Optional[str]) -> None:
        impl = self._ensure_implementation(result.spectrum_id, team_id)
        # Методологии присланного результата дозаполняют/заменяют известные.
        for meth in result.methodologies:
            replaced = False
            for i, existing in enumerate(impl.spectrum_result.methodologies):
                if existing.methodology_id == meth.methodology_id:
                    impl.spectrum_result.methodologies[i] = meth
                    replaced = True
                    break
            if not replaced:
                impl.spectrum_result.methodologies.append(meth)

        if result.spectrum_name:
            impl.spectrum_result.spectrum_name = result.spectrum_name
        impl.spectrum_result.is_complete = result.is_complete
        self._refresh_metrics(impl)

    def _note_arrival(self, spectrum_id: int, team_id: str) -> None:
        self._arrival_counter += 1
        key = (spectrum_id, team_id)
        if key not in self._first_arrival:
            self._first_arrival[key] = self._arrival_counter
        self._last_arrival[key] = self._arrival_counter
        self._arrival_seq[key] = self._arrival_counter

    def _refresh_metrics(self, impl: _Implementation) -> None:
        """Пересчитывает метрики реализации для сравнения и валидации.

        Допускает, что в результате с нарушенным форматом могут оказаться
        чужие объекты: такие элементы не считаются, реализация уже помечена
        как отклонённая."""
        spec = impl.spectrum_result
        methods = [m for m in spec.methodologies
                   if isinstance(m, MethodologyResult)]
        impl.methodologies_received = len(methods)
        impl.answers_received = sum(
            len({a.question_id for a in m.answers if isinstance(a, Answer)})
            for m in methods)

        # Ожидаемые величины считаются единообразно для всех команд:
        # число методик — из декларации, число вопросов — максимум по всем
        # реализациям спектра (одинаковый знаменатель для сравнения).
        methods_total = 0
        decl = self._declarations.get(spec.spectrum_id)
        if decl is not None:
            impl.methodologies_expected = len(decl.methodology_ids)
            for mid in decl.methodology_ids:
                methods_total = max(methods_total,
                                    self._methodology_question_count(mid))
        impl.answers_expected = max(impl.answers_expected or 0, methods_total,
                                    self._answers_received_in_spectrum(spec.spectrum_id))
        # blocked сбрасывает только успешный приём корректного результата:
        # отклонённая реализация должна остаться отклонённой.
        if not impl.format_problems:
            impl.blocked = False

    def _answers_received_in_spectrum(self, spectrum_id: int) -> int:
        """Максимум ответов среди реализаций спектра — общий масштаб полноты.

        Элементы с нарушенным форматом пропускаются: реализация уже помечена
        как отклонённая и не участвует в сравнении."""
        best = 0
        for impl in self._implementations.get(spectrum_id, {}).values():
            total = sum(
                len({a.question_id for a in m.answers if isinstance(a, Answer)})
                for m in impl.spectrum_result.methodologies
                if isinstance(m, MethodologyResult)
            )
            best = max(best, total)
        return best

    # -------------------------------------------------------- валидация

    def _validate_spectrum(self, result: SpectrumResult) -> List[str]:
        problems = []
        if not isinstance(result, SpectrumResult):
            return [f"ожидался SpectrumResult, получено {type(result).__name__}"]

        if not isinstance(result.methodologies, list):
            problems.append("methodologies должен быть списком")
            return problems

        seen_meth: set = set()
        for meth in result.methodologies:
            if not isinstance(meth, MethodologyResult):
                problems.append(
                    f"элемент methodologies должен быть MethodologyResult, "
                    f"получено {type(meth).__name__}")
                continue
            if meth.methodology_id in seen_meth:
                problems.append(
                    f"дубликат методики {meth.methodology_id} в спектре "
                    f"{result.spectrum_id}")
            seen_meth.add(meth.methodology_id)
            problems.extend(self._validate_methodology(meth))

        return problems

    def _validate_methodology(self, result: MethodologyResult) -> List[str]:
        problems = []
        if not isinstance(result, MethodologyResult):
            return [f"ожидался MethodologyResult, получено {type(result).__name__}"]

        if not isinstance(result.scales, list):
            problems.append(
                f"методика {result.methodology_id}: scales должен быть списком")

        seen_answers: set = set()
        for ans in result.answers:
            if not isinstance(ans, Answer):
                problems.append(
                    f"методика {result.methodology_id}: ответ должен быть "
                    f"Answer, получено {type(ans).__name__}")
                continue
            if ans.question_id in seen_answers:
                problems.append(
                    f"методика {result.methodology_id}: дубликат ответа "
                    f"на вопрос {ans.question_id}")
            seen_answers.add(ans.question_id)
            if not isinstance(ans.score, int):
                problems.append(
                    f"методика {result.methodology_id}: score ответа "
                    f"{ans.question_id} должен быть int, получено "
                    f"{type(ans.score).__name__}")

        seen_scales: set = set()
        for scale in result.scales:
            if not isinstance(scale, ScaleResult):
                problems.append(
                    f"методика {result.methodology_id}: шкала должна быть "
                    f"ScaleResult, получено {type(scale).__name__}")
                continue
            if scale.scale_id in seen_scales:
                problems.append(
                    f"методика {result.methodology_id}: дубликат шкалы "
                    f"{scale.scale_id}")
            seen_scales.add(scale.scale_id)

        return problems

    def _set_error(self, err: str) -> None:
        self.last_error = err


# Реализация интерфейса: ResultsCollector реализует контракт напрямую.
class SimpleResultsCollector(IResultsCollector):
    """Сборщик результатов с экспортом в Excel (.xlsx).

    Совмещает приём результатов (контракт `IResultsCollector`) и хранение
    сессий. `build_portrait` формирует «Портрет личности». Результаты
    выгружаются в несколько листов: сессии, методики, ответы, шкалы.
    """

    def __init__(self, export_path: str = "survey_results.xlsx",
                 criteria: Optional[SelectionCriteria] = None):
        self.export_path = export_path
        self.criteria = criteria or SelectionCriteria()
        self.sessions: Dict[str, SurveySession] = {}
        self.last_error = ""
        self._impl = ResultsCollector(export_path=None, criteria=self.criteria)
        self._questions: Dict[int, Question] = {}

    def set_questions(self, blocks: List[IThematicBlock]) -> None:
        """Регистрирует тексты вопросов, чтобы выгружать их вместе с ответами.

        Вызывается перед прохождением опроса; источник — те же блоки, которые
        регистрируются в движке. Без этого в листе «Ответы» останутся только
        ID вопросов.
        """
        for block in blocks:
            for mid in block.get_methodology_ids():
                for question in block.get_questions(mid):
                    self._questions[question.id] = question

    def declare_spectrum(self, declaration: SpectrumDeclaration) -> bool:
        return self._impl.declare_spectrum(declaration)

    def submit_spectrum_result(self, result: SpectrumResult,
                               team_id: Optional[str] = None) -> bool:
        ok = self._impl.submit_spectrum_result(result, team_id)
        self.last_error = self._impl.get_last_error()
        return ok

    def submit_methodology_result(self, result: MethodologyResult,
                                  team_id: Optional[str] = None) -> bool:
        ok = self._impl.submit_methodology_result(result, team_id)
        self.last_error = self._impl.get_last_error()
        return ok

    def submit_session(self, session: SurveySession) -> bool:
        self.sessions[session.session_id] = session
        self.last_error = ""
        return self._export_to_xlsx()

    def get_session(self, session_id: str) -> Optional[SurveySession]:
        return self.sessions.get(session_id)

    def get_all_sessions(self) -> List[SurveySession]:
        return list(self.sessions.values())

    def get_last_error(self) -> str:
        return self._impl.get_last_error() or self.last_error

    def build_portrait(self, session: SurveySession,
                       criteria: Optional[SelectionCriteria] = None) -> PersonalityPortrait:
        return self._impl.build_portrait(session, criteria)

    def export_portrait(self, portrait: PersonalityPortrait,
                        path: Optional[str] = None) -> bool:
        # Не перезаписываем `export_path`: после выгрузки портрета результаты
        # должны по-прежнему писаться в файл результатов.
        target = path or self.export_path
        return self._export_portrait_xlsx(portrait, target)

    # ------------------------------------------------------------ экспорт

    @staticmethod
    def _cell(value: Any) -> Any:
        """Приводит значение к типу, который понимает Excel."""
        if value is None:
            return ""
        if isinstance(value, datetime):
            return human_datetime(value)
        if isinstance(value, dict):
            return "; ".join(f"{k}: {SimpleResultsCollector._cell(v)}"
                             for k, v in value.items())
        if isinstance(value, (list, tuple, set)):
            return "; ".join(SimpleResultsCollector._cell(v) for v in value)
        if isinstance(value, (str, int, float, bool)):
            return value
        return str(value)

    @staticmethod
    def _make_workbook():
        """Создаёт книгу без пустой стартовой страницы."""
        from openpyxl import Workbook

        workbook = Workbook()
        workbook.remove(workbook.active)
        return workbook

    @staticmethod
    def _write_sheet(workbook, title: str, headers: List[str],
                     rows: List[List[Any]],
                     level_column: int = 0) -> None:
        """Записывает плоскую таблицу: шапка, данные, фильтр, ширина колонок.

        ``level_column`` — номер колонки с текстовым уровнем (1-based); её
        ячейки подсвечиваются по категории выраженности.
        """
        from openpyxl.styles import Alignment, Font, PatternFill

        ws = workbook.create_sheet(title)
        ws.append(headers)
        for row in rows:
            ws.append([SimpleResultsCollector._cell(v) for v in row])

        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="305496")
            cell.alignment = Alignment(vertical="center")
        if level_column:
            from .levels import LEVEL_STYLES, level_class
            idx = level_column - 1
            for row_number, row in enumerate(rows, 2):
                if idx >= len(row):
                    continue
                style = LEVEL_STYLES.get(level_class(str(row[idx])))
                if not style or style["fill"] == "FFFFFF":
                    continue
                cell = ws.cell(row=row_number, column=level_column)
                cell.fill = PatternFill("solid", fgColor=style["fill"])
                cell.font = Font(color=style["font"])
        ws.freeze_panes = "A2"
        if rows:
            ws.auto_filter.ref = ws.dimensions
        for idx, header in enumerate(headers, 1):
            sample = [len(str(header))]
            sample += [len(str(row[idx - 1])) for row in rows[:200]
                       if idx <= len(row)]
            width = min(max(max(sample) + 2, 12), 60)
            ws.column_dimensions[ws.cell(row=1, column=idx).column_letter].width = width

    @staticmethod
    def _save(workbook, path: str) -> None:
        import os

        os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
        workbook.save(path)

    def _export_to_xlsx(self) -> bool:
        """Выгружает все сессии в results.xlsx (листы: сессии, методики, ответы, шкалы)."""
        try:
            workbook = self._make_workbook()
        except ImportError as e:
            self._set_error(f"Для выгрузки в Excel нужен openpyxl: {e}")
            return False
        session_rows: List[List[Any]] = []
        methodology_rows: List[List[Any]] = []
        answer_rows: List[List[Any]] = []
        scale_rows: List[List[Any]] = []

        for session in self.sessions.values():
            session_rows.append([
                session.respondent.name,
                human_group(session.respondent.metadata),
                status_label(session.status),
                session.started_at,
                session.completed_at,
                len(session.all_answers),
            ])
            for spec in session.spectra_results:
                spectrum = [spec.spectrum_name]
                for m in spec.methodologies:
                    method = [m.methodology_name]
                    methodology_rows.append(spectrum + method + [
                        m.is_complete, m.error_message, len(m.answers),
                    ])
                    for a in m.answers:
                        question = self._questions.get(a.question_id)
                        answer_rows.append(spectrum + method + [
                            question.text if question else "",
                            question.options if question else [],
                            a.raw_value,
                            match_score(m.methodology_id, a.question_id,
                                        a.raw_value, a.score),
                        ])
                    for s in m.scales:
                        scale_rows.append(spectrum + method + [
                            s.scale_name, s.raw_score,
                            s.max_possible_score, s.interpretation,
                        ])

        self._write_sheet(workbook, "Сессия", [
            "ФИО", "Группа", "Статус", "Начало", "Окончание", "Ответов",
        ], session_rows)
        self._write_sheet(workbook, "Методики", [
            "Спектр", "Методика", "Завершена", "Ошибка", "Ответов",
        ], methodology_rows)
        self._write_sheet(workbook, "Ответы", [
            "Спектр", "Методика", "Вопрос", "Варианты ответа", "Ответ", "Балл",
        ], answer_rows)
        self._write_sheet(workbook, "Шкалы", [
            "Спектр", "Методика", "Шкала", "Балл", "Максимум", "Интерпретация",
        ], scale_rows, level_column=6)

        try:
            self._save(workbook, self.export_path)
            return True
        except Exception as e:
            self._set_error(f"Не удалось сохранить Excel: {e}")
            return False

    def _export_portrait_xlsx(self, portrait: PersonalityPortrait,
                              path: str) -> bool:
        """Выгружает «Портрет личности» в .xlsx со сводкой по спектрам и шкалам."""
        try:
            workbook = self._make_workbook()
        except ImportError as e:
            self._set_error(f"Для выгрузки в Excel нужен openpyxl: {e}")
            return False
        session = self.sessions.get(portrait.session_id)
        group = human_group(session.respondent.metadata) if session else ""
        portrait_rows: List[List[Any]] = [[
            portrait.respondent_name, group,
            portrait.started_at, portrait.completed_at,
            portrait.total_questions, portrait.total_answers,
            "да" if portrait.is_complete else "нет",
            portrait.problems, portrait.notes,
        ]]
        spectrum_rows: List[List[Any]] = []
        methodology_rows: List[List[Any]] = []
        scale_rows: List[List[Any]] = []
        conclusion_rows: List[List[Any]] = []
        note_rows: List[List[Any]] = []

        for problem in portrait.problems:
            note_rows.append(["Портрет", "", "Проблема", problem])
        for note in portrait.notes:
            note_rows.append(["Портрет", "", "Примечание", note])

        for spec in portrait.spectra:
            spectrum_rows.append([
                spec.spectrum_name, spec.is_complete, spec.problems, spec.notes,
            ])
            for problem in spec.problems:
                note_rows.append(["Спектр", spec.spectrum_name, "Проблема", problem])
            for note in spec.notes:
                note_rows.append(["Спектр", spec.spectrum_name, "Примечание", note])
            for m in spec.methodologies:
                methodology_rows.append([
                    spec.spectrum_name, m.methodology_name, m.is_complete,
                    m.error_message,
                ])
                for sc in m.scales:
                    scale_rows.append([
                        spec.spectrum_name, m.methodology_name,
                        sc.scale_name, sc.raw_score,
                        sc.max_possible_score, sc.interpretation,
                    ])
                    variants = list(sc.conclusion_variants)
                    conclusion_rows.append([
                        spec.spectrum_name, m.methodology_name, sc.scale_name,
                        sc.raw_score, sc.max_possible_score, sc.interpretation,
                        variants[0] if variants else sc.conclusion,
                        variants[1] if len(variants) > 1 else "",
                        variants[2] if len(variants) > 2 else "",
                    ])

        self._write_sheet(workbook, "Портрет", [
            "ФИО", "Группа", "Начало", "Окончание",
            "Вопросов", "Ответов", "Завершён", "Проблемы", "Примечания",
        ], portrait_rows)
        self._write_sheet(workbook, "Спектры", [
            "Спектр", "Завершён", "Проблемы", "Примечания",
        ], spectrum_rows)
        self._write_sheet(workbook, "Методики", [
            "Спектр", "Методика", "Завершена", "Ошибка",
        ], methodology_rows)
        self._write_sheet(workbook, "Шкалы", [
            "Спектр", "Методика", "Шкала", "Балл", "Максимум", "Интерпретация",
        ], scale_rows, level_column=6)
        self._write_sheet(workbook, "Выводы", [
            "Спектр", "Методика", "Шкала", "Балл", "Максимум", "Интерпретация",
            "Вывод (основной)", "Вариант 2", "Вариант 3",
        ], conclusion_rows, level_column=6)
        self._write_sheet(workbook, "Замечания", [
            "Уровень", "Спектр", "Тип", "Текст",
        ], note_rows)

        try:
            self._save(workbook, path)
            return True
        except Exception as e:
            self._set_error(f"Не удалось сохранить портрет: {e}")
            return False

    def _set_error(self, err: str) -> None:
        self.last_error = err


__all__ = [
    "ResultsCollector", "SimpleResultsCollector", "SelectionCriteria",
    "SpectrumDeclaration", "PersonalityPortrait", "SpectrumReport",
]
