"""
Движок опроса — система психологической диагностики.
Этап 1: Движок опроса
"""

from .contracts import (
    Question, Answer, ScaleResult, MethodologyResult,
    SpectrumResult, Respondent, SurveySession,
    AnswerType, QuestionDirection, NavigationAction,
    SpectrumDeclaration, SelectionCriteria, PersonalityPortrait, SpectrumReport
)
from .interfaces import IThematicBlock, IResultsCollector, IUIHandler
from .engine import SurveyEngine
from .collector import ResultsCollector, SimpleResultsCollector
from .exceptions import SurveyException
from .levels import level_class, LEVEL_STYLES
from .formatting import status_label, human_datetime, human_group
from .methodology_blocks import create_all_blocks, validate_keys
from .console_ui import ConsoleUIHandler

__all__ = [
    "Question", "Answer", "ScaleResult", "MethodologyResult",
    "SpectrumResult", "Respondent", "SurveySession",
    "AnswerType", "QuestionDirection", "NavigationAction",
    "SpectrumDeclaration", "SelectionCriteria", "PersonalityPortrait",
    "SpectrumReport",
    "IThematicBlock", "IResultsCollector", "IUIHandler",
    "SurveyEngine", "SurveyException",
    "level_class", "LEVEL_STYLES",
    "status_label", "human_datetime", "human_group",
    "ResultsCollector", "SimpleResultsCollector",
    "ConsoleUIHandler",
    "create_all_blocks",
    "validate_keys",
]

__version__ = "1.0.0"