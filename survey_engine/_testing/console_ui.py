import os
import sys
import time
from typing import Optional
from datetime import datetime
from ..contracts import AnswerType, Question, SurveySession, NavigationAction
from ..interfaces import IUIHandler

# Формат группы общий для консоли и веб-интерфейса — живёт в `validation.py`
# и реэкспортируется здесь для совместимости.
from ..validation import GROUP_PATTERN, normalize_group, is_valid_group


class ConsoleUIHandler(IUIHandler):
    def __init__(self, colored: bool = True):
        self.colored = colored and self._supports_color()
    
    def _supports_color(self) -> bool:
        return sys.stdout.isatty()
    
    def _clear_screen(self) -> None:
        """Очищает экран.

        На Windows `os.system('cls')` запускает отдельный консольный процесс,
        который забирает символы, уже введённые пользователем (буфер ввода
        консоли). Из-за этого ответ иногда терялся и появлялась ошибка
        «Пустой ответ». Поэтому сначала включаем ANSI-режим и чистим экран
        escape-последовательностью, а `cls` оставляем запасным вариантом.
        """
        if os.name == "nt":
            try:
                import ctypes

                kernel = ctypes.windll.kernel32
                handle = kernel.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
                mode = ctypes.c_uint32()
                if kernel.GetConsoleMode(handle, ctypes.byref(mode)):
                    # ENABLE_VIRTUAL_TERMINAL_PROCESSING
                    kernel.SetConsoleMode(handle, mode.value | 0x0004)
                print("\x1b[2J\x1b[H", end="", flush=True)
                return
            except Exception:
                pass
        os.system('cls' if os.name == 'nt' else 'clear')
    
    def _print_line(self, char: str, width: int = 70) -> None:
        print(char * width)
    
    def _print_centered(self, text: str, width: int = 70) -> None:
        padding = (width - len(text)) // 2
        print(' ' * max(0, padding) + text)
    
    def _print_wrapped(self, text: str, width: int = 70) -> None:
        words = text.split()
        line = ""
        line_len = 0
        for word in words:
            if line_len + len(word) + 1 > width:
                print(line)
                line = word
                line_len = len(word)
            else:
                if line:
                    line += " "
                line += word
                line_len += len(word) + 1
        if line:
            print(line)
    
    def _format_time(self, dt: Optional[datetime]) -> str:
        if not dt:
            return "нет данных"
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    
    def _color(self, code: str) -> str:
        return code if self.colored else ""

    def _read_line(self, prompt_hint: str = "") -> Optional[str]:
        """Читает строку ввода, не роняя программу при EOF/KeyboardInterrupt.

        Возвращает None, если ввод недоступен (конец потока или прерывание):
        вызывающий код трактует это как отказ/выход, а не как аварию.
        """
        try:
            return input()
        except (EOFError, KeyboardInterrupt):
            return None

    def _wait_enter(self, hint: str = "") -> None:
        """Пауза до нажатия Enter; при недоступном вводе просто продолжает."""
        try:
            input()
        except (EOFError, KeyboardInterrupt):
            pass

    def wait_for_enter(self, hint: str = "") -> None:
        """Публичная пауза до нажатия Enter (для вызывающего кода)."""
        self._wait_enter(hint)

    def get_respondent_name(self, default_name: str) -> str:
        """Запрашивает ФИО, сохраняя прежнее значение по умолчанию.

        Пустая строка оставляет значение по умолчанию. Если ввод недоступен,
        также используется значение по умолчанию.
        """
        print(f"\nВведите ФИО респондента [{default_name}]: ", end="", flush=True)
        raw = self._read_line()
        if raw is None:
            return default_name
        return raw.strip() or default_name

    def get_respondent_group(self, default_group: str = "") -> str:
        """Запрашивает обязательную группу в формате «ИС-25-21С».

        Пустой ввод берёт значение по умолчанию; некорректный формат
        показывает пояснение и запрашивает группу снова.
        """
        default_group = normalize_group(default_group)
        while True:
            suffix = f" [{default_group}]" if default_group else ""
            print(f"\nГруппа{suffix} (формат ИС-25-21С): ", end="", flush=True)
            raw = self._read_line()
            if raw is None:
                return default_group or "Не указана"
            group = normalize_group(raw) or default_group
            if is_valid_group(group):
                return group
            if not group:
                print("Введите группу — без неё продолжить нельзя.")
            else:
                print(f"Группа «{group}» не подходит: нужен формат ИС-25-21С "
                      "(две буквы - две цифры - две цифры и буква).")

    def show_welcome(self, message: str) -> None:
        self._clear_screen()
        self._print_line('=', 70)
        self._print_centered(message, 70)
        self._print_line('=', 70)
        print("\nНажмите Enter, чтобы начать...")
        self._wait_enter()
    
    def show_instruction(self, instruction: str) -> None:
        self._clear_screen()
        self._print_line('-', 70)
        print("ИНСТРУКЦИЯ:")
        self._print_line('-', 70)
        print(instruction)
        self._print_line('-', 70)
        print("Нажмите Enter для продолжения...")
        self._wait_enter()
    
    def show_question(self, question: Question, current: int, total: int) -> None:
        self._clear_screen()
        
        self.show_progress(current, total, "")
        print()
        
        header = f"Вопрос {current} из {total}"
        self._print_line('-', 70)
        print(header)
        self._print_line('-', 70)
        
        self._print_wrapped(question.text, 70)
        print()
        
        if question.options:
            print("Варианты ответа:")
            for opt in question.options:
                print(f"  {opt}")

    def show_progress(self, current: int, total: int, spectrum_name: str) -> None:
        width = 50
        progress = current / total if total > 0 else 0.0
        filled = int(progress * width)
        
        print("\r[", end="")
        print(self._color("\033[32m"), end="")
        print("█" * filled, end="")
        print(self._color("\033[0m"), end="")
        print("░" * (width - filled), end="")
        print(f"] {int(progress * 100):3d}%", end="")
        
        if spectrum_name:
            print(f" | {spectrum_name}", end="")
        print(f" ({current}/{total})", end="")
        sys.stdout.flush()
    
    def show_error(self, error: str) -> None:
        print(self._color("\033[31m"), end="")
        print(f"\n[ОШИБКА] {error}")
        print(self._color("\033[0m"), end="")
        time.sleep(1.5)
    
    def show_results(self, session: SurveySession) -> None:
        self._clear_screen()
        self._print_line('=', 70)
        self._print_centered("РЕЗУЛЬТАТЫ ОПРОСА", 70)
        self._print_line('=', 70)
        
        print(f"\nРеспондент: {session.respondent.name}"
              f"{' (ID: ' + session.respondent.id + ')' if session.respondent.id else ''}")
        print(f"Сессия: {session.session_id}")
        print(f"Статус: {session.status}")
        print(f"Начато: {self._format_time(session.started_at)}")
        if session.completed_at:
            print(f"Завершено: {self._format_time(session.completed_at)}")
        print(f"Всего ответов: {len(session.all_answers)}")
        
        self._print_line('-', 70)
        
        for spectrum in session.spectra_results:
            print(f"\n▶ Спектр: {spectrum.spectrum_name} {'✓' if spectrum.is_complete else '✗'}")
            self._print_line('-', 50)
            
            for meth in spectrum.methodologies:
                label = f"  Методика {meth.methodology_id}"
                if meth.methodology_name:
                    label += f": {meth.methodology_name}"
                if not meth.is_complete:
                    label += " ✗"
                print(label)
                if meth.error_message:
                    print(f"    ! {meth.error_message}")
                if not meth.scales:
                    if meth.methodology_id == 15:
                        print("    Текстовые ответы сохранены; требуется ручная "
                              "оценка психологом (максимум 46 баллов).")
                    else:
                        print("    Нет данных")
                    continue

                for scale in meth.scales:
                    print(f"    {scale.scale_name}: {scale.raw_score}/{scale.max_possible_score}", end="")
                    if scale.interpretation:
                        print(f" — {scale.interpretation}")
                    else:
                        print()
                    if scale.conclusion:
                        print(f"      {scale.conclusion}")
        
        self._print_line('=', 70)
        print("\nНажмите Enter для выхода...")
        self._wait_enter()
    
    def show_spectrum_transition(self, from_spectrum: str, to_spectrum: str) -> None:
        self._clear_screen()
        self._print_line('*', 70)
        print("\nПереход к следующему блоку:")
        if from_spectrum:
            print(f"  Завершён: {from_spectrum}")
        print(f"  Начинаем: {to_spectrum}")
        self._print_line('*', 70)
        print("\nНажмите Enter для продолжения...")
        self._wait_enter()
    
    def show_completion(self, message: str) -> None:
        self._clear_screen()
        self._print_line('=', 70)
        self._print_centered(message, 70)
        self._print_line('=', 70)
    
    def get_answer(self, question: Question) -> str:
        """Читает ответ. Недоступный ввод возвращает "" — движок переспросит.

        Приглашение печатается здесь, а не при показе вопроса: тогда после
        ошибки («Пустой ответ», «Неверный ответ») пользователь снова видит
        `> ` и понимает, что ждёт ввода.
        """
        print("\n> ", end="", flush=True)
        raw = self._read_line()
        if raw is None:
            return ""
        answer = raw.strip()
        if question.answer_type == AnswerType.LIKERT_5_META:
            return answer
        return answer.lower()

    def get_navigation_action(self) -> NavigationAction:
        """Читает команду навигации. Недоступный ввод трактуется как NEXT,
        а не как неявный выход: стек EOF из конвейера не должен молча
        обрывать опрос."""
        print("\n[Enter=Далее, b=Назад, q=Выйти]: ", end="", flush=True)
        inp = self._read_line()
        if inp is None:
            return NavigationAction.NEXT
        inp = inp.strip().lower()
        if inp in ('b', 'back', 'назад'):
            return NavigationAction.PREVIOUS
        if inp in ('q', 'quit', 'выход'):
            return NavigationAction.QUIT
        return NavigationAction.NEXT
    def show_portrait(self, portrait) -> None:
        """Экран «Портрет личности» — сводный отчёт по всем спектрам."""
        from .contracts import PersonalityPortrait, SpectrumReport
        self._clear_screen()
        self._print_line('=', 70)
        self._print_centered("ПОРТРЕТ ЛИЧНОСТИ", 70)
        self._print_line('=', 70)

        print(f"\nРеспондент: {portrait.respondent_name}"
              f"{' (ID: ' + portrait.respondent_id + ')' if portrait.respondent_id else ''}")
        print(f"Сессия: {portrait.session_id}")
        print(f"Начато: {self._format_time(portrait.started_at)}")
        if portrait.completed_at:
            print(f"Завершено: {self._format_time(portrait.completed_at)}")
        print(f"Ответов: {portrait.total_answers}"
              f"{' из ' + str(portrait.total_questions) if portrait.total_questions else ''}")

        self._print_line('-', 70)

        for spectrum in portrait.spectra:
            mark = '✓' if spectrum.is_complete else '✗'
            print(f"\n▶ Спектр: {spectrum.spectrum_name} {mark}")
            self._print_line('-', 50)
            if spectrum.chosen_team_id:
                print(f"  Команда: {spectrum.chosen_team_id}")
            if spectrum.rejected_team_ids:
                print(f"  Отклонены: {', '.join(spectrum.rejected_team_ids)}")

            for problem in spectrum.problems:
                print(f"    ! {problem}")

            for note in spectrum.notes:
                print(f"    · {note}")

            for meth in spectrum.methodologies:
                label = f"  Методика {meth.methodology_id}"
                if meth.methodology_name:
                    label += f": {meth.methodology_name}"
                print(label)
                if not meth.scales and meth.methodology_id == 15:
                    print("    Текстовые ответы сохранены; требуется ручная "
                          "оценка психологом (максимум 46 баллов).")
                for scale in meth.scales:
                    print(f"    {scale.scale_name}: "
                          f"{scale.raw_score}/{scale.max_possible_score}", end="")
                    if scale.interpretation:
                        print(f" — {scale.interpretation}")
                    else:
                        print()
                    if scale.conclusion:
                        print(f"      {scale.conclusion}")

        if portrait.problems:
            self._print_line('-', 70)
            print("\nПроблемы отчёта:")
            for problem in portrait.problems:
                print(f"  ! {problem}")

        if portrait.notes:
            self._print_line('-', 70)
            print("\nПримечания:")
            for note in portrait.notes:
                print(f"  · {note}")

        self._print_line('=', 70)
        print(f"\nИтог: {'портрет полный' if portrait.is_complete else 'есть незакрытые позиции'}")
        print("\nНажмите Enter для выхода...")
        self._wait_enter()