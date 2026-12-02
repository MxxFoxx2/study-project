#!/usr/bin/env python3
"""Создаёт первого администратора (командная строка).

Публичной регистрации нет, поэтому первую учётную запись администратора
нужно создать вручную:

    python -m webapp.init_admin admin

Пароль запрашивается скрыто; минимальная длина — 8 символов. Путь к БД
берётся из WEBAPP_DB (по умолчанию webapp/users.sqlite3).
"""

import argparse
import getpass
import sqlite3
import sys

from .db import connect, create_user, default_db_path, init_db, get_user_by_username


def main() -> int:
    parser = argparse.ArgumentParser(description="Создание администратора")
    parser.add_argument("username", nargs="?", help="логин администратора")
    parser.add_argument("--db", default="", help="путь к БД (иначе WEBAPP_DB)")
    args = parser.parse_args()

    db_path = args.db or default_db_path()
    init_db(db_path)

    username = (args.username or input("Логин администратора: ")).strip()
    if not username:
        print("[ОШИБКА] Логин не может быть пустым.")
        return 1

    password = getpass.getpass("Пароль (не менее 8 символов): ")
    confirm = getpass.getpass("Повторите пароль: ")
    if password != confirm:
        print("[ОШИБКА] Пароли не совпадают.")
        return 1
    if len(password) < 8:
        print("[ОШИБКА] Пароль слишком короткий.")
        return 1

    conn = connect(db_path)
    try:
        if get_user_by_username(conn, username) is not None:
            print(f"[ОШИБКА] Пользователь «{username}» уже существует.")
            return 1
        create_user(
            conn, username=username, password=password, role="admin",
            full_name="Администратор", group_code="АДМИН", created_by="cli",
        )
    except sqlite3.IntegrityError:
        print(f"[ОШИБКА] Пользователь «{username}» уже существует.")
        return 1
    finally:
        conn.close()

    print(f"Администратор «{username}» создан. Теперь войдите через /login.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
