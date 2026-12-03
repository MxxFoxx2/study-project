"""Хранилище пользователей (SQLite, только стандартная библиотека)."""

import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import List, Optional

from .security import hash_password


def default_db_path() -> str:
    """Путь к БД по умолчанию; переопределяется переменной WEBAPP_DB."""
    return os.environ.get("WEBAPP_DB", str(Path(__file__).with_name("users.sqlite3")))


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(path: str) -> None:
    """Создаёт таблицу пользователей, если её ещё нет."""
    conn = connect(path)
    try:
        with conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id            INTEGER PRIMARY KEY AUTOINCREMENT,
                    username      TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    password_hash TEXT NOT NULL,
                    role          TEXT NOT NULL CHECK (role IN ('admin', 'student')),
                    full_name     TEXT NOT NULL,
                    group_code    TEXT NOT NULL,
                    is_active     INTEGER NOT NULL DEFAULT 1,
                    created_at    TEXT NOT NULL DEFAULT (datetime('now')),
                    created_by    TEXT NOT NULL DEFAULT ''
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS survey_progress (
                    user_id       INTEGER PRIMARY KEY,
                    step          INTEGER NOT NULL DEFAULT 0,
                    answers       TEXT NOT NULL DEFAULT '{}',
                    status        TEXT NOT NULL DEFAULT 'in_progress',
                    started_at    TEXT NOT NULL DEFAULT (datetime('now')),
                    completed_at  TEXT,
                    session_id    TEXT,
                    results_path  TEXT,
                    portrait_path TEXT,
                    summary       TEXT,
                    FOREIGN KEY (user_id) REFERENCES users(id)
                )
            """)
            # Ручная оценка M15 психологом: баллы по критериям и категории умений.
            conn.execute("""
                CREATE TABLE IF NOT EXISTS manual_assessment (
                    user_id    INTEGER PRIMARY KEY,
                    scores     TEXT NOT NULL DEFAULT '{}',
                    categories TEXT NOT NULL DEFAULT '{}',
                    total      INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT,
                    updated_by TEXT NOT NULL DEFAULT '',
                    FOREIGN KEY (user_id) REFERENCES users(id)
                )
            """)
    finally:
        conn.close()


def get_user(conn: sqlite3.Connection, user_id: int) -> Optional[sqlite3.Row]:
    return conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


def get_user_by_username(conn: sqlite3.Connection,
                         username: str) -> Optional[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM users WHERE username = ? COLLATE NOCASE", (username,)
    ).fetchone()


def list_users(conn: sqlite3.Connection) -> List[sqlite3.Row]:
    return conn.execute(
        "SELECT id, username, role, full_name, group_code, is_active, "
        "created_at, created_by FROM users ORDER BY id"
    ).fetchall()


def create_user(conn: sqlite3.Connection, *, username: str, password: str,
                role: str, full_name: str, group_code: str,
                created_by: str) -> int:
    """Создаёт пользователя; бросает sqlite3.IntegrityError при дубле логина."""
    with conn:
        cursor = conn.execute(
            "INSERT INTO users (username, password_hash, role, full_name, "
            "group_code, created_by) VALUES (?, ?, ?, ?, ?, ?)",
            (username, hash_password(password), role, full_name,
             group_code, created_by),
        )
    return int(cursor.lastrowid)


def set_active(conn: sqlite3.Connection, user_id: int, active: bool) -> bool:
    with conn:
        cursor = conn.execute(
            "UPDATE users SET is_active = ? WHERE id = ?",
            (1 if active else 0, user_id),
        )
    return cursor.rowcount > 0


def delete_user(conn: sqlite3.Connection, user_id: int) -> bool:
    with conn:
        conn.execute("DELETE FROM survey_progress WHERE user_id = ?", (user_id,))
        cursor = conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
    return cursor.rowcount > 0


def count_admins(conn: sqlite3.Connection) -> int:
    row = conn.execute(
        "SELECT COUNT(*) AS n FROM users "
        "WHERE role = 'admin' AND is_active = 1"
    ).fetchone()
    return int(row["n"])


# ------------------------------------------------------------- прогресс опроса

def get_progress(conn: sqlite3.Connection, user_id: int) -> Optional[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM survey_progress WHERE user_id = ?", (user_id,)
    ).fetchone()


@contextmanager
def edit_progress(conn: sqlite3.Connection, user_id: int):
    """Читает прогресс в транзакции, которая блокирует параллельную запись."""
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        yield get_progress(conn, user_id)


def create_progress(conn: sqlite3.Connection, user_id: int) -> bool:
    """Создаёт прогресс только при первом запуске опроса."""
    with conn:
        cursor = conn.execute(
            "INSERT INTO survey_progress (user_id) VALUES (?) "
            "ON CONFLICT(user_id) DO NOTHING",
            (user_id,),
        )
    return cursor.rowcount == 1


def update_progress(conn: sqlite3.Connection, user_id: int, **fields) -> None:
    """Обновляет прогресс в транзакции вызывающего кода."""
    if not fields:
        return
    if "answers" in fields and not isinstance(fields["answers"], str):
        fields["answers"] = json.dumps(fields["answers"], ensure_ascii=False)
    if "summary" in fields and not isinstance(fields["summary"], str):
        fields["summary"] = json.dumps(fields["summary"], ensure_ascii=False)
    assignments = ", ".join(f"{key} = ?" for key in fields)
    values = list(fields.values()) + [user_id]
    conn.execute(
        f"UPDATE survey_progress SET {assignments} WHERE user_id = ?",
        values,
    )


# ------------------------------------------------------- ручная оценка M15

def get_manual_assessment(conn: sqlite3.Connection,
                          user_id: int) -> Optional[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM manual_assessment WHERE user_id = ?", (user_id,)
    ).fetchone()


def save_manual_assessment(conn: sqlite3.Connection, user_id: int, *,
                           scores: dict, categories: dict, total: int,
                           updated_by: str) -> None:
    """Сохраняет (или обновляет) ручную оценку M15 одним JSON-блобом."""
    with conn:
        conn.execute(
            "INSERT INTO manual_assessment "
            "(user_id, scores, categories, total, updated_at, updated_by) "
            "VALUES (?, ?, ?, ?, datetime('now'), ?) "
            "ON CONFLICT(user_id) DO UPDATE SET "
            "scores=excluded.scores, categories=excluded.categories, "
            "total=excluded.total, updated_at=excluded.updated_at, "
            "updated_by=excluded.updated_by",
            (user_id, json.dumps(scores, ensure_ascii=False),
             json.dumps(categories, ensure_ascii=False), total, updated_by),
        )
