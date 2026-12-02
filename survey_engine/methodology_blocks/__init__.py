"""Пакет методик Этапа 2: 20 методик, 9 спектров."""

from .factory import create_spectrum_block, create_all_blocks, validate_keys
from .scales import SCALES, REVERSE, MATCH_KEYS, MULTI_KEYS, DERIVED
from .items import TEXTS
from .spec import MethodologySpec, ScaleSpec, AnswerSpec, AnswerOption
from .blocks import MethodologyBlock

__all__ = [
    "SCALES", "REVERSE", "MATCH_KEYS", "MULTI_KEYS", "DERIVED",
    "TEXTS",
    "create_spectrum_block",
    "create_all_blocks",
    "validate_keys",
    "MethodologyBlock",
    "MethodologySpec",
    "ScaleSpec",
    "AnswerSpec",
    "AnswerOption",
]