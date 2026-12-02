import time
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from .contracts import (
    Question, Answer, ScaleResult, MethodologyResult,
    SpectrumResult, Respondent, SurveySession, NavigationAction,
    QuestionDirection, SpectrumDeclaration
)
from .interfaces import IThematicBlock, IResultsCollector, IUIHandler
from .exceptions import SurveyException


# Максимум попыток ввода ответа на один вопрос до фиксации ошибки ввода.
# Защита от бесконечного цикла, если блок ошибочно отвергает любой ввод.
_MAX_ANSWER_RETRIES = 5

# Максимум попыток ввода команды навигации.
_MAX_NAV_RETRIES = 5

# Статусы, при которых опрос прерывается.
# "error" сюда НЕ входит: по решению Этапа 1 сбой методики или
# некорректный ответ помечаются в её результате, остальные методики и
# спектры проходятся, а сессия остаётся со статусом "error".
_BROKEN_STATUSES = ("interrupted",)


@dataclass(frozen=True)
class Position:
    """Уникальная позиция вопроса в опросе: спектр → методика → вопрос."""
    spectrum_idx: int
    methodology_idx: int
    question_idx: int

    def as_key(self) -> Tuple[int, int, int]:
        return (self.spectrum_idx, self.methodology_idx, self.question_idx)


@dataclass
class NavPoint:
    spectrum_idx: int
    methodology_idx: int
    question_idx: int


class SurveyEngine:
    """Движок опроса (Этап 1).

    Показывает вопросы зарегистрированных тематических блоков строго
    последовательно, принимает и валидирует ответы, группирует их по спектрам
    и методикам и передаёт результаты сборщику.

    Инварианты:
      * вопрос повторяется, пока не введён один из допустимых вариантов —
        пустой ввод не считается выбором и не продвигает опрос;
      * `PREVIOUS` работает на любом вопросе, кроме первого: возврат идёт на
        предыдущий вопрос с перезапросом ответа, в том числе через границу
        методики и спектра;
      * ни один введённый ответ не теряется (включая прерывание и сбои блока);
      * сбой одного блока/методики не отменяет результаты остальных;
      * на любой ввод пользователя движок не зацикливается.
    """

    def __init__(self, ui: IUIHandler, collector: Optional[IResultsCollector] = None,
                 team_id: Optional[str] = None):
        self.ui = ui
        self.collector = collector
        self.team_id = team_id
        self.blocks: Dict[int, IThematicBlock] = {}
        self.spectrum_order: List[int] = []

        self.current_session: Optional[SurveySession] = None
        self.current_spectrum_idx = 0
        self.current_methodology_idx = 0
        self.current_question_idx = 0
        self.navigation_history: List[NavPoint] = []

        self._spectrum_results: Dict[int, SpectrumResult] = {}
        self._spectrum_sequence: List[int] = []
        # Ответы по позициям — источник истины для навигации и итоговой сборки.
        self._answers: Dict[Tuple[int, int, int], Answer] = {}
        # Уже переданные сборщику результаты (по spect/meth) для актуализации.
        self._finalized: set = set()

    # ------------------------------------------------------------------ API

    def register_block(self, block: IThematicBlock) -> None:
        sid = block.get_spectrum_id()
        if sid in self.blocks:
            raise SurveyException(SurveyException.Code.BLOCK_NOT_FOUND,
                f"Спектр {sid} уже зарегистрирован")
        self.blocks[sid] = block
        self.spectrum_order.append(sid)

    def set_spectrum_order(self, order: List[int]) -> None:
        self.spectrum_order = order

    def start_session(self, respondent: Respondent) -> SurveySession:
        session = SurveySession()
        session.respondent = respondent
        session.started_at = datetime.now()
        session.status = "in_progress"

        self.current_session = session
        self.current_spectrum_idx = 0
        self.current_methodology_idx = 0
        self.current_question_idx = 0
        self.navigation_history.clear()
        self._spectrum_results = {}
        self._spectrum_sequence = []
        self._answers = {}
        self._finalized = set()

        self.ui.show_welcome("Добро пожаловать в системе психологической диагностики")

        return self.current_session

    def run_survey(self, respondent: Respondent) -> SurveySession:
        self.start_session(respondent)

        try:
            positions = self._positions()
            total_questions = len(positions)
            current = 0

            self._declare_spectra(positions)

            while 0 <= current < total_questions:
                pos = positions[current]
                self.current_spectrum_idx = pos.spectrum_idx
                self.current_methodology_idx = pos.methodology_idx
                self.current_question_idx = pos.question_idx

                if self.current_session.status in _BROKEN_STATUSES:
                    break

                block = self._block_at(pos.spectrum_idx)
                if block is None:
                    raise SurveyException(SurveyException.Code.BLOCK_NOT_FOUND,
                        f"Спектр {self.spectrum_order[pos.spectrum_idx]} "
                        f"не зарегистрирован")
                self._enter_scope(block, pos, current, positions)

                try:
                    step = self._run_question(block, pos, current, positions)
                except SurveyException as e:
                    # Блок сломан: ответы по остальным вопросам сохраняются,
                    # сбой фиксируется в результате, опрос продолжается.
                    self._record_block_error(block, pos, e)
                    step = current + 1

                if step == SurveyEngine_QUIT:
                    break
                if step == _GO_BACK:
                    # Возврат на предыдущий вопрос с перезапросом ответа.
                    prev = self._previous_position(positions, pos)
                    if prev is None:
                        self.ui.show_error("Это первый вопрос опроса — назад вернуться нельзя.")
                        continue
                    current = prev
                    self._drop_answer(prev)
                    continue
                current = step

            self._complete_spectra(positions)

            if self.current_session.status == "in_progress":
                self._complete_session()
            elif self.current_session.status == "error":
                # Ошибка не прерывает остальные методики: время завершения
                # фиксируется после обработки всего опроса, а не в момент
                # обнаружения первого некорректного ответа.
                self.current_session.completed_at = datetime.now()

        except SurveyException as e:
            self._abort_session(e, "Ошибка опроса")
        except Exception as e:
            self._abort_session(e, "Непредвиденная ошибка")

        if self.collector:
            self.collector.submit_session(self.current_session)

        completion_msg = "Опрос успешно завершён!" if self.current_session.status == "completed" \
            else f"Опрос завершён со статусом: {self.current_session.status}"
        self.ui.show_completion(completion_msg)

        return self.current_session

    # ------------------------------------------------------- декларации

    def _declare_spectra(self, positions: List[Position]) -> None:
        """Сообщает сборщику, какие спектры должны прислать результаты.

        Без декларации сборщик не отличит «спектр молчит» от «спектр обязан
        был прислать результат и не прислал».
        """
        if self.collector is None:
            return
        declare = getattr(self.collector, "declare_spectrum", None)
        if declare is None:
            return

        seen: set = set()
        for pos in positions:
            block = self._block_at(pos.spectrum_idx)
            if block is None:
                continue
            spectrum_id = self.spectrum_order[pos.spectrum_idx]
            if spectrum_id in seen:
                continue
            seen.add(spectrum_id)
            try:
                declare(SpectrumDeclaration(
                    spectrum_id=spectrum_id,
                    methodology_ids=block.get_methodology_ids(),
                    team_id=self.team_id
                ))
            except Exception:
                # Сбой декларации не должен останавливать опрос.
                self.ui.show_error(
                    f"Сборщик отклонил декларацию спектра {spectrum_id}")

    def _submit_to_collector(self, submit_name: str, payload) -> bool:
        """Передаёт результат сборщику с указанием команды-исполнителя."""
        if self.collector is None:
            return False
        submit = getattr(self.collector, submit_name, None)
        if submit is None:
            return False
        try:
            if self.team_id:
                return bool(submit(payload, self.team_id))
            return bool(submit(payload))
        except Exception as e:
            self.ui.show_error(f"Ошибка передачи в сборщик: {e}")
            return False

    # --------------------------------------------------------------- позиции

    def _positions(self) -> List[Position]:
        """Все позиции вопросов опроса в установленном порядке."""
        positions: List[Position] = []
        for spec_idx, spectrum_id in enumerate(self.spectrum_order):
            block = self.blocks.get(spectrum_id)
            if block is None:
                # Не зарегистрированный спектр в порядке — ошибка конфигурации.
                raise SurveyException(SurveyException.Code.BLOCK_NOT_FOUND,
                    f"Спектр {spectrum_id} не зарегистрирован")
            for meth_idx, methodology_id in enumerate(block.get_methodology_ids()):
                for q_idx in range(block.get_question_count(methodology_id)):
                    positions.append(Position(spec_idx, meth_idx, q_idx))
        return positions

    def _block_at(self, spec_idx: int) -> Optional[IThematicBlock]:
        if not 0 <= spec_idx < len(self.spectrum_order):
            return None
        return self.blocks.get(self.spectrum_order[spec_idx])

    def _methodology_at(self, pos: Position) -> Tuple[Optional[IThematicBlock],
                                                     Optional[int], str]:
        block = self._block_at(pos.spectrum_idx)
        if block is None:
            return None, None, ""
        ids = block.get_methodology_ids()
        if not 0 <= pos.methodology_idx < len(ids):
            return None, None, ""
        methodology_id = ids[pos.methodology_idx]
        return block, methodology_id, block.get_spectrum_name()

    def _previous_position(self, positions: List[Position], pos: Position) -> Optional[int]:
        """Индекс ближайшей предыдущей позиции. Возврат всегда идёт ровно на
        один вопрос назад, чтобы порядок прохождения сохранялся."""
        for idx in range(len(positions) - 1, -1, -1):
            if positions[idx].as_key() == pos.as_key():
                return idx - 1 if idx > 0 else None
        return None

    def _record_block_error(self, block: IThematicBlock, pos: Position,
                            error: SurveyException) -> None:
        """Фиксирует сбой блока: ответы сохраняются, проблема отражается
        в результате методики и статусе сессии."""
        methodology_id = self._methodology_id(block, pos)
        spec = self._spectrum_results.get(block.get_spectrum_id())
        if spec is None:
            spec = SpectrumResult(spectrum_id=block.get_spectrum_id(),
                                  spectrum_name=block.get_spectrum_name())
            self._spectrum_results[block.get_spectrum_id()] = spec
            self._spectrum_sequence.append(block.get_spectrum_id())
        if methodology_id is not None:
            for meth in spec.methodologies:
                if meth.methodology_id == methodology_id:
                    meth.is_complete = False
                    meth.error_message = "; ".join(
                        filter(None, [meth.error_message, str(error)]))
                    break
        self.ui.show_error(f"Ошибка опроса: {error}")
        self.current_session.status = "error"

    def _enter_scope(self, block: IThematicBlock, pos: Position, index: int,
                     positions: List[Position]) -> None:
        """Показывает переход между спектрами и инструкцию при входе в новую
        методику (первый вопрос методики).

        Инструкция берётся у блока через `get_instruction`. Если её нет, на
        первом спектре показывается общая инструкция спектра, а внутри
        спектра — короткая общая фраза.
        """
        if pos.question_idx != 0:
            return

        if pos.methodology_idx == 0 and index > 0:
            prev_block = self._block_at(positions[index - 1].spectrum_idx)
            if prev_block is not None and prev_block is not block:
                self.ui.show_spectrum_transition(prev_block.get_spectrum_name(),
                                                 block.get_spectrum_name())

        instruction = ""
        getter = getattr(block, "get_instruction", None)
        methodology_id = self._methodology_id(block, pos)
        if getter is not None and methodology_id is not None:
            instruction = getter(methodology_id) or ""

        if instruction:
            self.ui.show_instruction(instruction)
        elif pos.methodology_idx == 0:
            self._show_spectrum_instruction(block)
        else:
            self.ui.show_instruction(
                "Пожалуйста, отвечайте на следующие вопросы честно.")

    def _show_spectrum_instruction(self, block: IThematicBlock) -> None:
        instr = f"Спектр: {block.get_spectrum_name()}\n"
        instr += "Пожалуйста, отвечайте на следующие вопросы честно.\n"
        self.ui.show_instruction(instr)

    # ----------------------------------------------------------- прохождение

    def _run_question(self, block: IThematicBlock, pos: Position,
                      index: int, positions: List[Position]) -> int:
        """Показывает один вопрос и обрабатывает навигацию.

        Возвращает: индекс следующей позиции, -1 для возврата назад,
        либо SurveyEngine_QUIT при выходе."""
        methodology_id = self._methodology_id(block, pos)
        question = block.get_question(methodology_id, pos.question_idx + 1)
        if question is None:
            raise SurveyException(SurveyException.Code.QUESTION_NOT_FOUND,
                f"Вопрос {pos.question_idx + 1} не найден в методике {methodology_id}")

        self.ui.show_progress(index + 1, len(positions), block.get_spectrum_name())
        self.ui.show_question(question, index + 1, len(positions))

        answer = self._get_validated_answer(block, pos, question)
        self._answers[pos.as_key()] = answer

        self.navigation_history.append(NavPoint(
            self.current_spectrum_idx, self.current_methodology_idx, self.current_question_idx
        ))

        action = self._get_navigation_action()
        if action == NavigationAction.NEXT:
            self._finalize_if_leaving_methodology(block, pos, index, positions)
            return index + 1
        if action == NavigationAction.PREVIOUS:
            self._finalize_if_leaving_methodology(block, pos, index, positions)
            return _GO_BACK
        if action == NavigationAction.QUIT:
            self._finalize_if_leaving_methodology(block, pos, index, positions)
            self.current_session.status = "interrupted"
            self.current_session.completed_at = datetime.now()
            return SurveyEngine_QUIT
        return index + 1

    def _methodology_id(self, block: IThematicBlock, pos: Position) -> Optional[int]:
        ids = block.get_methodology_ids()
        if 0 <= pos.methodology_idx < len(ids):
            return ids[pos.methodology_idx]
        return None

    def _finalize_if_leaving_methodology(self, block: IThematicBlock, pos: Position,
                                        index: int, positions: List[Position]) -> None:
        """Фиксирует результат методики, если следующая позиция уже вне неё
        (включая границу спектра и конец опроса)."""
        next_pos = positions[index + 1] if index + 1 < len(positions) else None
        same_methodology = next_pos is not None and \
            (next_pos.spectrum_idx, next_pos.methodology_idx) == \
            (pos.spectrum_idx, pos.methodology_idx)
        if same_methodology:
            return

        methodology_id = self._methodology_id(block, pos)
        if methodology_id is not None:
            self._finalize_methodology(block, methodology_id,
                                       block.get_question_count(methodology_id))

    def _get_navigation_action(self) -> NavigationAction:
        """Читает команду навигации, отбрасывая нераспознанный ввод."""
        for _ in range(_MAX_NAV_RETRIES):
            action = self.ui.get_navigation_action()
            if action != NavigationAction.INVALID:
                return action
            self.ui.show_error("Неверная команда навигации, повторите ввод.")
        return NavigationAction.NEXT

    def _get_validated_answer(self, block: IThematicBlock, pos: Position,
                              question: Question) -> Answer:
        """Принимает ответ. Пустой и нераспознанный ввод не считается
        ответом — вопрос задаётся снова с подсказкой формата; после лимита
        попыток ответ фиксируется ошибочным, чтобы опрос не зациклился.

        Переход к следующему вопросу открывается только после принятого
        ответа: интерфейсного пропуска вопроса нет.
        """
        methodology_id = self._methodology_id(block, pos)
        last_raw = ""
        for _ in range(_MAX_ANSWER_RETRIES):
            raw = self.ui.get_answer(question)
            last_raw = raw

            if not raw.strip():
                self.ui.show_error(
                    f"Пустой ответ. {block.get_answer_format_hint(methodology_id, question.id)}"
                )
                continue

            if block.validate_answer(methodology_id, question.id, raw):
                # ответ приводится к виду, в котором он записан в ключах
                canonical = raw
                normalize = getattr(block, "normalize_answer", None)
                if normalize is not None:
                    canonical = normalize(methodology_id, question.id, raw)
                return Answer(
                    question_id=question.id,
                    raw_value=canonical,
                    score=self._compute_score(question, canonical),
                    is_valid=True,
                    is_skipped=False
                )

            self.ui.show_error(
                f"Неверный ответ. {block.get_answer_format_hint(methodology_id, question.id)}"
            )
            block.clear_error()

        return Answer(
            question_id=question.id,
            raw_value=last_raw,
            score=0,
            is_valid=False,
            is_skipped=False
        )

    def _compute_score(self, question: Question, raw_answer: str) -> int:
        score = question.scoring_map.get(raw_answer, 0)

        if question.direction == QuestionDirection.REVERSE:
            # Обратный балл: (max + min) - прямой. Для шкал 1..N это
            # привычное (N + 1) - балл, для шкал 0..6 (методика 7) — 6 - балл.
            values = list(question.scoring_map.values())
            if values:
                score = (max(values) + min(values)) - score

        return score

    def _drop_answer(self, index: int) -> None:
        """Снимает ответ с позиции: вопрос будет задан заново."""
        positions = self._positions()
        if 0 <= index < len(positions):
            self._answers.pop(positions[index].as_key(), None)

    # ------------------------------------------------------ сбор результатов

    def _complete_spectra(self, positions: List[Position]) -> None:
        """Финальная сборка: результаты пересчитываются из всех ответов
        (включая перезапрошенные при возврате), затем передаются сборщику
        ровно по одному разу на методологию и спектр."""
        done_methods: set = set()
        for pos in positions:
            block, methodology_id, _ = self._methodology_at(pos)
            if block is None or methodology_id is None:
                continue
            key = (block.get_spectrum_id(), methodology_id)
            if key in done_methods:
                continue
            done_methods.add(key)
            self._finalize_methodology(block, methodology_id,
                                       block.get_question_count(methodology_id))
            if self.collector:
                # Результат берём по id методики: после возврата назад
                # методика пересчитывается и заменяется на своём месте в
                # списке, поэтому `methodologies[-1]` может быть чужой.
                spec = self._spectrum_results[block.get_spectrum_id()]
                result = next(
                    (m for m in spec.methodologies
                     if m.methodology_id == methodology_id),
                    None)
                if result is not None:
                    self._submit_to_collector(
                        "submit_methodology_result", result)
        self._sync_session_answers()

        emitted: set = set()
        for spec_idx in range(len(self.spectrum_order)):
            block = self._block_at(spec_idx)
            if block is None or block.get_spectrum_id() in emitted:
                continue
            emitted.add(block.get_spectrum_id())
            self._finalize_spectrum(block)

    def _methodology_answers(self, methodology_id: int) -> List[Answer]:
        """Все ответы по методике в порядке её вопросов."""
        out: List[Answer] = []
        for pos in self._positions():
            block, mid, _ = self._methodology_at(pos)
            if mid != methodology_id:
                continue
            ans = self._answers.get(pos.as_key())
            if ans is not None:
                out.append(ans)
        return out

    def _finalize_methodology(self, block: IThematicBlock, methodology_id: int,
                              question_count: int) -> None:
        answers = self._methodology_answers(methodology_id)

        result = MethodologyResult(methodology_id=methodology_id)
        result.answers = answers
        name_getter = getattr(block, "get_methodology_name", None)
        if name_getter is not None:
            result.methodology_name = name_getter(methodology_id)
        if not result.methodology_name:
            result.methodology_name = f"Методика {methodology_id}"

        invalid = [a for a in answers if not a.is_valid and not a.is_skipped]
        skipped = [a for a in answers if a.is_skipped]
        problems: List[str] = []

        if question_count > 0 and len(answers) < question_count:
            problems.append(f"собрано ответов {len(answers)} из {question_count}")
        if invalid:
            problems.append(f"некорректных ответов: {len(invalid)}")
        if skipped:
            problems.append(f"пропущено вопросов: {len(skipped)}")

        block_error = self._drain_block_error(block)
        if block_error:
            problems.append(block_error)

        result.is_complete = (question_count > 0 and not problems)
        result.error_message = "; ".join(problems)

        try:
            result.scales = block.calculate_scores(methodology_id, answers)
            for scale in result.scales:
                scale.interpretation = block.interpret_scale(
                    methodology_id, scale.scale_id, scale.raw_score
                )
        except SurveyException as e:
            self._fail_methodology(result, f"ошибка блока: {e}")
        except Exception as e:
            # Сломанный блок не должен ронять сессию: ответы уже сохранены.
            self._fail_methodology(result, f"непредвиденная ошибка блока: {e}")

        self._store_methodology_result(block, result)
        self._mark_error(result)

    def _fail_methodology(self, result: MethodologyResult, reason: str) -> None:
        result.scales = []
        result.is_complete = False
        result.error_message = "; ".join(filter(None, [result.error_message, reason]))
        result.block_failed = True

    def _drain_block_error(self, block: IThematicBlock) -> str:
        try:
            err = block.get_last_error()
        except Exception:
            return ""
        try:
            block.clear_error()
        except Exception:
            pass
        return err

    def _mark_error(self, result: MethodologyResult) -> None:
        """Некорректные ответы фиксируются в статусе сессии; сбой самого
        блока диагностируется по его результату, сессия всё равно доводится
        до конца, чтобы остальные данные сохранились."""
        if result.block_failed:
            return
        if "некорректных ответов" in result.error_message:
            self.current_session.status = "error"

    def _store_methodology_result(self, block: IThematicBlock,
                                  result: MethodologyResult) -> None:
        spec_id = block.get_spectrum_id()
        spec = self._spectrum_results.get(spec_id)
        if spec is None:
            spec = SpectrumResult(
                spectrum_id=spec_id,
                spectrum_name=block.get_spectrum_name(),
                is_complete=True
            )
            self._spectrum_results[spec_id] = spec
            self._spectrum_sequence.append(spec_id)

        for i, existing in enumerate(spec.methodologies):
            if existing.methodology_id == result.methodology_id:
                spec.methodologies[i] = result
                return
        spec.methodologies.append(result)

    def _finalize_spectrum(self, block: IThematicBlock) -> None:
        spec_id = block.get_spectrum_id()
        spec = self._spectrum_results.get(spec_id)
        if spec is None:
            spec = SpectrumResult(
                spectrum_id=spec_id,
                spectrum_name=block.get_spectrum_name(),
                is_complete=True
            )
            self._spectrum_results[spec_id] = spec
            self._spectrum_sequence.append(spec_id)

        spec.is_complete = all(meth.is_complete for meth in spec.methodologies)

        self.current_session.spectra_results = [
            self._spectrum_results[sid] for sid in self._spectrum_sequence
            if sid in self._spectrum_results
        ]

        self._submit_to_collector("submit_spectrum_result", spec)

    def _sync_session_answers(self) -> None:
        """all_answers = все ответы опроса в порядке позиций, без дублей
        и потерь."""
        if self.current_session is None:
            return
        self.current_session.all_answers = self._all_answers_in_order()

    def _all_answers_in_order(self) -> List[Answer]:
        answers: List[Answer] = []
        for pos in self._positions():
            ans = self._answers.get(pos.as_key())
            if ans is not None:
                answers.append(ans)
        return answers

    def _abort_session(self, error: Exception, prefix: str) -> None:
        self.current_session.status = "error"
        self.current_session.completed_at = datetime.now()
        self.ui.show_error(f"{prefix}: {error}")

    def _complete_session(self) -> None:
        self.current_session.completed_at = datetime.now()
        self.current_session.is_complete = True
        self.current_session.status = "completed"
        self.current_session.respondent.completed_at = self.current_session.completed_at
        self.current_session.respondent.is_complete = True

    # ------------------------------------------------------------- прогресс

    def _count_total_questions(self) -> int:
        return len(self._positions())


# Сигналы управления прохождением (выходящие за диапазон индексов позиций).
SurveyEngine_QUIT = -2
_GO_BACK = -1
