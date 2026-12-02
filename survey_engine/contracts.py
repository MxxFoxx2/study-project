from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional, List, Dict, Any
from uuid import uuid4


class AnswerType(Enum):
    YES_NO_DONT_KNOW = "YES_NO_DONT_KNOW"
    LIKERT_5 = "LIKERT_5"
    LIKERT_4_QUALITY = "LIKERT_4_QUALITY"
    MULTIPLE_CHOICE_4 = "MULTIPLE_CHOICE_4"
    LIKERT_4_FREQUENCY = "LIKERT_4_FREQUENCY"
    LIKERT_7 = "LIKERT_7"
    LIKERT_5_META = "LIKERT_5_META"


class QuestionDirection(Enum):
    DIRECT = "DIRECT"
    REVERSE = "REVERSE"


class NavigationAction(Enum):
    NEXT = "NEXT"
    PREVIOUS = "PREVIOUS"
    QUIT = "QUIT"
    INVALID = "INVALID"


class SurveyException(Exception):
    class Code(Enum):
        BLOCK_NOT_FOUND = "BLOCK_NOT_FOUND"
        METHODOLOGY_NOT_FOUND = "METHODOLOGY_NOT_FOUND"
        QUESTION_NOT_FOUND = "QUESTION_NOT_FOUND"
        INVALID_ANSWER = "INVALID_ANSWER"
        SCORING_ERROR = "SCORING_ERROR"
        COLLECTOR_ERROR = "COLLECTOR_ERROR"
        SESSION_ERROR = "SESSION_ERROR"
        NAVIGATION_ERROR = "NAVIGATION_ERROR"

    def __init__(self, code: Code, message: str):
        super().__init__(message)
        self.code = code


@dataclass
class Question:
    id: int
    methodology_id: int
    spectrum_id: int
    local_index: int
    text: str
    answer_type: AnswerType
    direction: QuestionDirection = QuestionDirection.DIRECT
    scoring_map: Dict[str, int] = field(default_factory=dict)
    options: List[str] = field(default_factory=list)
    scale_ids: List[int] = field(default_factory=list)


@dataclass
class Answer:
    question_id: int
    raw_value: str
    score: int
    is_valid: bool
    is_skipped: bool
    timestamp: datetime = field(default_factory=datetime.now)


@dataclass
class ScaleResult:
    scale_id: int
    scale_name: str
    methodology_id: int
    raw_score: int = 0
    max_possible_score: int = 0
    interpretation: str = ""
    # развёрнутый текстовый вывод по шкале (Этап 2, «Разработчик (2)»)
    conclusion: str = ""
    # несколько вариантов формулировки вывода для одного уровня: основной
    # вывод — в `conclusion`, остальные — для выбора психологом
    conclusion_variants: List[str] = field(default_factory=list)


@dataclass
class MethodologyResult:
    methodology_id: int
    methodology_name: str = ""
    scales: List[ScaleResult] = field(default_factory=list)
    answers: List[Answer] = field(default_factory=list)
    is_complete: bool = False
    error_message: str = ""
    block_failed: bool = False


@dataclass
class SpectrumResult:
    spectrum_id: int
    spectrum_name: str
    methodologies: List[MethodologyResult] = field(default_factory=list)
    is_complete: bool = False


@dataclass
class Respondent:
    id: str = field(default_factory=lambda: f"RESP-{uuid4().hex[:12]}")
    name: str = ""
    metadata: Dict[str, str] = field(default_factory=dict)
    started_at: datetime = field(default_factory=datetime.now)
    completed_at: Optional[datetime] = None
    is_complete: bool = False


@dataclass
class SurveySession:
    session_id: str = field(default_factory=lambda: f"SES-{datetime.now().strftime('%Y-%m-%d-%H-%M-%S')}-{uuid4().hex[:6]}")
    respondent: Respondent = field(default_factory=Respondent)
    spectra_results: List[SpectrumResult] = field(default_factory=list)
    all_answers: List[Answer] = field(default_factory=list)
    started_at: datetime = field(default_factory=datetime.now)
    completed_at: Optional[datetime] = None
    is_complete: bool = False
    status: str = "in_progress"


@dataclass
class SpectrumDeclaration:
    """Ожидаемый сборщиком спектр: декларируется до приёма результатов.

    Нужен, чтобы отличить «спектр молчит, потому что ещё не ответил» от
    «спектр обязан был прислать результат и не прислал».
    """
    spectrum_id: int
    methodology_ids: List[int] = field(default_factory=list)
    team_id: Optional[str] = None
    partner_team_id: Optional[str] = None


@dataclass
class SpectrumReport:
    """Итог по одному спектру в «Портрете личности»."""
    spectrum_id: int
    spectrum_name: str
    is_complete: bool = False
    chosen_team_id: Optional[str] = None
    rejected_team_ids: List[str] = field(default_factory=list)
    methodologies: List[MethodologyResult] = field(default_factory=list)
    problems: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)


@dataclass
class PersonalityPortrait:
    """Сводный отчёт «Портрет личности» по всем спектрам.

    Инварианты: все задекларированные спектры присутствуют ровно один раз;
    отклонённые реализации сохранены в аудите, но не попадают в портрет.
    """
    session_id: str
    respondent_name: str
    respondent_id: str
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    total_questions: int = 0
    total_answers: int = 0
    spectra: List[SpectrumReport] = field(default_factory=list)
    problems: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)
    is_complete: bool = False


@dataclass
class SelectionCriteria:
    """Критерии выбора лучшей реализации из пары (согласованы с заказчиком).

    Веса упорядочены по приоритету: корректность → полнота → скорость.
    """
    correctness_weight: float = 1.0
    completeness_weight: float = 0.6
    speed_weight: float = 0.4
    min_correctness: float = 1.0   # ниже — реализация не допускается
    min_completeness: float = 0.5  # доля отвеченных вопросов

    def validate(self) -> List[str]:
        problems = []
        total = self.correctness_weight + self.completeness_weight + self.speed_weight
        if total <= 0:
            problems.append("Сумма весов критериев должна быть положительной")
        if not 0 <= self.min_correctness <= 1:
            problems.append("min_correctness должен быть в диапазоне [0, 1]")
        if not 0 <= self.min_completeness <= 1:
            problems.append("min_completeness должен быть в диапазоне [0, 1]")
        return problems