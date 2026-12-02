from abc import ABC, abstractmethod
from typing import List, Optional, Dict, Any
from .contracts import (
    Question, Answer, ScaleResult, MethodologyResult,
    SpectrumResult, Respondent, SurveySession, NavigationAction,
    SpectrumDeclaration, SelectionCriteria, PersonalityPortrait
)


class IThematicBlock(ABC):
    @abstractmethod
    def get_spectrum_id(self) -> int:
        pass
    
    @abstractmethod
    def get_spectrum_name(self) -> str:
        pass

    def get_instruction(self, methodology_id: int) -> str:
        """Текст инструкции методики (ТЗ, этап 1: «инструкцию и вопросы»).

        Необязательный метод: блок может не иметь инструкции — тогда
        возвращается пустая строка и движок показывает общую инструкцию
        спектра.
        """
        return ""

    def get_methodology_name(self, methodology_id: int) -> str:
        """Официальное наименование методики для отчётов и портрета.

        Необязательный метод: во время опроса названия не показываются
        (ТЗ, этап 1), но в результатах нужно именно название методики,
        а не спектра. Пустая строка — движок подставит «Методика N».
        """
        return ""

    def normalize_answer(self, methodology_id: int, question_id: int, answer: str) -> str:
        """Приводит сырой ответ к каноническому виду (регистр, пробелы).

        Необязательный метод: по умолчанию ответ не меняется. Нужен, когда
        интерфейс приводит ввод к нижнему регистру, а ключи методики записаны
        заглавными буквами (M14) — иначе валидный ответ не совпадёт с ключом.
        """
        return answer

    def get_answer_keys(self, methodology_id: int, question_id: int) -> List[str]:
        """Ключи (канонические значения) ответов, допустимые для вопроса.

        Необязательный метод: пустой список — у вопроса нет фиксированных
        вариантов (M15, свободный текст).
        """
        return []
    
    @abstractmethod
    def get_methodology_ids(self) -> List[int]:
        pass
    
    @abstractmethod
    def get_questions(self, methodology_id: int) -> List[Question]:
        pass
    
    @abstractmethod
    def get_question(self, methodology_id: int, local_index: int) -> Optional[Question]:
        pass
    
    @abstractmethod
    def get_question_count(self, methodology_id: int) -> int:
        pass
    
    @abstractmethod
    def calculate_scores(self, methodology_id: int, answers: List[Answer]) -> List[ScaleResult]:
        pass
    
    @abstractmethod
    def interpret_scale(self, methodology_id: int, scale_id: int, raw_score: int) -> str:
        pass
    
    @abstractmethod
    def validate_answer(self, methodology_id: int, question_id: int, answer: str) -> bool:
        pass
    
    @abstractmethod
    def get_answer_format_hint(self, methodology_id: int, question_id: int) -> str:
        pass
    
    @abstractmethod
    def get_last_error(self) -> str:
        pass
    
    @abstractmethod
    def clear_error(self) -> None:
        pass


class IResultsCollector(ABC):
    """Приёмник результатов от тематических блоков.

    Блоки приходят от пар команд (по одной на спектр), поэтому приём идёт с
    указанием `team_id`, а итоговый «Портрет личности» содержит по одному
    результату на спектр — лучшую из присланных реализаций.
    """

    @abstractmethod
    def declare_spectrum(self, declaration: SpectrumDeclaration) -> bool:
        """Регистрирует ожидаемый спектр (до приёма результатов)."""
        pass

    @abstractmethod
    def submit_spectrum_result(self, result: SpectrumResult,
                               team_id: Optional[str] = None) -> bool:
        pass

    @abstractmethod
    def submit_methodology_result(self, result: MethodologyResult,
                                  team_id: Optional[str] = None) -> bool:
        pass

    @abstractmethod
    def submit_session(self, session: SurveySession) -> bool:
        pass

    @abstractmethod
    def get_session(self, session_id: str) -> Optional[SurveySession]:
        pass

    @abstractmethod
    def get_all_sessions(self) -> List[SurveySession]:
        pass

    @abstractmethod
    def get_last_error(self) -> str:
        pass

    @abstractmethod
    def build_portrait(self, session: SurveySession,
                       criteria: SelectionCriteria) -> PersonalityPortrait:
        """Формирует сводный «Портрет личности».

        Выбирает лучшую реализацию из пары по критериям, проверяет наличие
        всех методик и целостность данных, фиксирует проблемы в отчёте.
        """
        pass


class IUIHandler(ABC):
    @abstractmethod
    def show_welcome(self, message: str) -> None:
        pass
    
    @abstractmethod
    def show_instruction(self, instruction: str) -> None:
        pass
    
    @abstractmethod
    def show_question(self, question: Question, current: int, total: int) -> None:
        pass
    
    @abstractmethod
    def show_progress(self, current: int, total: int, spectrum_name: str) -> None:
        pass
    
    @abstractmethod
    def show_error(self, error: str) -> None:
        pass
    
    @abstractmethod
    def show_results(self, session: SurveySession) -> None:
        pass

    @abstractmethod
    def show_portrait(self, portrait) -> None:
        """Экран сводного «Портрета личности» (итог работы сборщика)."""
        pass

    @abstractmethod
    def show_spectrum_transition(self, from_spectrum: str, to_spectrum: str) -> None:
        pass
    
    @abstractmethod
    def show_completion(self, message: str) -> None:
        pass
    
    @abstractmethod
    def get_answer(self, question: Question) -> str:
        """Сырой ответ пользователя.

        Переход к следующему вопросу открывается только после принятого
        ответа, поэтому пустая строка (или None/EOF) означает «ответ не
        введён»: движок переспросит вопрос и не покажет навигацию.
        """
        pass

    def confirm_skip(self) -> bool:
        """Зарезервировано; движок этот метод не вызывает.

        Интерфейсного пропуска вопроса нет: «продолжить» доступно только
        после ответа. Поле `Answer.is_skipped` остаётся для данных, где
        ответ отсутствует (импорт/передача неполного результата).
        """
        return False
    
    @abstractmethod
    def get_navigation_action(self) -> NavigationAction:
        pass