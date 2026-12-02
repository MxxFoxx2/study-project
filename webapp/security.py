"""Хэширование паролей, CSRF-токены и ключ подписи сессий.

Внешних зависимостей, кроме Flask, нет: пароли хэшируются стандартной
библиотекой через PBKDF2-HMAC-SHA256.
"""

import hashlib
import hmac
import os
import secrets
from pathlib import Path

PBKDF2_ITERATIONS = 200_000


def hash_password(password: str) -> str:
    """Возвращает строку вида pbkdf2_sha256$итерации$соль$хэш."""
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS
    )
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """Проверяет пароль против сохранённого хэша.constant-time сравнением."""
    try:
        algorithm, iterations, salt_hex, digest_hex = stored.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"),
            bytes.fromhex(salt_hex), int(iterations),
        )
        return hmac.compare_digest(digest.hex(), digest_hex)
    except (ValueError, TypeError, AttributeError):
        return False


def load_secret_key(path: str = "") -> str:
    """Берёт ключ из WEBAPP_SECRET_KEY или из локального файла.

    Файл создаётся при первом запуске, чтобы подпись сессий не менялась
    после перезапуска сервера.
    """
    env_key = os.environ.get("WEBAPP_SECRET_KEY", "").strip()
    if env_key:
        return env_key

    key_path = Path(path) if path else Path(__file__).with_name(".secret_key")
    if key_path.exists():
        saved = key_path.read_text(encoding="utf-8").strip()
        if saved:
            return saved

    key = secrets.token_hex(32)
    key_path.parent.mkdir(parents=True, exist_ok=True)
    key_path.write_text(key, encoding="utf-8")
    try:
        key_path.chmod(0o600)
    except OSError:
        pass  # Windows не поддерживает unix-права — это не критично.
    return key


def new_csrf_token() -> str:
    """Возвращает случайный токен для защиты форм от CSRF."""
    return secrets.token_urlsafe(32)
