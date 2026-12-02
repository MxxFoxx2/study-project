#!/usr/bin/env python3
"""
Кроссплатформенный запускатель системы психологической диагностики.

Использование:
    python run.py

Скрипт:
  1. Находит интерпретатор Python 3.8+ (текущий либо в PATH).
  2. Проверяет наличие внешних зависимостей и устанавливает их при наличии requirements.txt.
  3. Запускает main.py, сохраняя код возврата.
"""

import os
import shutil
import subprocess
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MAIN_PY = os.path.join(BASE_DIR, "main.py")
REQUIREMENTS = os.path.join(BASE_DIR, "survey_engine", "requirements.txt")
MIN_VERSION = (3, 8)


def find_interpreter() -> str:
    """Возвращает путь к интерпретатору Python 3.8+."""
    candidates = [sys.executable] + [
        shutil.which(name) for name in ("py", "python", "python3")
    ]
    for candidate in candidates:
        if not candidate:
            continue
        try:
            proc = subprocess.run(
                [candidate, "-c", "import sys; print('%d.%d' % sys.version_info[:2])"],
                capture_output=True, text=True, timeout=15,
            )
        except (OSError, subprocess.SubprocessError):
            continue
        if proc.returncode != 0:
            continue
        try:
            major, minor = (int(part) for part in proc.stdout.strip().split("."))
        except ValueError:
            continue
        if (major, minor) >= MIN_VERSION:
            return candidate
    return ""


def install_requirements(interpreter: str) -> None:
    if not os.path.isfile(REQUIREMENTS):
        return
    print("Установка зависимостей из requirements.txt...")
    proc = subprocess.run(
        [interpreter, "-m", "pip", "install", "-r", REQUIREMENTS,
         "--quiet", "--disable-pip-version-check"],
        cwd=BASE_DIR,
    )
    if proc.returncode != 0:
        print("[ПРЕДУПРЕЖДЕНИЕ] Не удалось установить зависимости, запуск продолжается.")


def main() -> int:
    if not os.path.isfile(MAIN_PY):
        print("[ОШИБКА] Не найден файл main.py рядом с запускатором.")
        return 1

    interpreter = find_interpreter()
    if not interpreter:
        print("[ОШИБКА] Python 3.8+ не найден. Установите его и добавьте в PATH:")
        print("        https://www.python.org/downloads/")
        return 1

    version = subprocess.run(
        [interpreter, "-c", "import sys; print('%d.%d.%d' % sys.version_info[:3])"],
        capture_output=True, text=True,
    ).stdout.strip()

    print("=" * 58)
    print("  Система психологической диагностики")
    print(f"  Python: {version}")
    print("=" * 58)

    install_requirements(interpreter)

    return subprocess.run([interpreter, MAIN_PY], cwd=BASE_DIR).returncode


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n\nПрервано пользователем.")
        sys.exit(0)
