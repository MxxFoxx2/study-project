"""Объединённый словарь текстов всех 20 методик."""

from .items_docx import TEXTS_DOCX
from .items_manual import TEXTS_MANUAL

TEXTS = {**TEXTS_DOCX, **TEXTS_MANUAL}

# быстрая проверка при импорте
if __name__ == "__main__":
    from collections import Counter
    for mid in range(1, 21):
        items = TEXTS.get(mid, {})
        print(f"M{mid}: {len(items)} items, keys={list(items.keys())[:5]}...")