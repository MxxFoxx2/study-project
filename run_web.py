#!/usr/bin/env python3
"""Удобный запускатель веб-версии системы психологической диагностики.

    python run_web.py                       # запустить всё «под ключ»
    python run_web.py --no-browser          # не открывать браузер
    python run_web.py --port 8080           # другой порт
    python run_web.py --init-admin admin    # создать администратора вручную

Что делает запускатор:
  1. Проверяет зависимости (Flask и openpyxl) и ставит их, если их нет.
  2. Создаёт БД и, если администраторов ещё нет, предлагает создать первого
     (пароль вводится скрыто; можно задать переменной WEBAPP_ADMIN_PASSWORD).
  3. Поднимает Flask на 127.0.0.1:5000 и открывает страницу входа в браузере.

Настройки через переменные окружения: WEBAPP_HOST, WEBAPP_PORT, WEBAPP_DB,
WEBAPP_SECRET_KEY, WEBAPP_ADMIN_PASSWORD. Для Windows есть run_web.bat —
достаточно двойного клика.
"""

import argparse
import getpass
import importlib.util
import os
import sqlite3
import subprocess
import sys
import threading
import webbrowser

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
REQUIREMENTS = (
    os.path.join(BASE_DIR, "webapp", "requirements.txt"),
    os.path.join(BASE_DIR, "survey_engine", "requirements.txt"),
)
MIN_PASSWORD_LENGTH = 8


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Запуск веб-интерфейса")
    parser.add_argument("--host", default=os.environ.get("WEBAPP_HOST", "127.0.0.1"),
                        help="адрес прослушивания (по умолчанию 127.0.0.1)")
    parser.add_argument("--port", type=int,
                        default=int(os.environ.get("WEBAPP_PORT", "5000")),
                        help="порт (по умолчанию 5000)")
    parser.add_argument("--no-browser", action="store_true",
                        help="не открывать браузер автоматически")
    parser.add_argument("--init-admin", metavar="LOGIN", default="",
                        help="создать администратора с этим логином")
    parser.add_argument("--skip-install", action="store_true",
                        help="не проверять и не устанавливать зависимости")
    return parser.parse_args(argv)


def dependencies_ready() -> bool:
    """Быстрая проверка: оба пакета уже доступны — pip можно не дёргать."""
    for module in ("flask", "openpyxl"):
        try:
            if importlib.util.find_spec(module) is None:
                return False
        except (ImportError, ValueError):
            return False
    return True


def install_requirements(skip: bool = False) -> None:
    if skip or dependencies_ready():
        return
    print("Установка зависимостей (Flask, openpyxl)...")
    for path in REQUIREMENTS:
        if not os.path.isfile(path):
            continue
        proc = subprocess.run(
            [sys.executable, "-m", "pip", "install", "-r", path,
             "--quiet", "--disable-pip-version-check"],
            cwd=BASE_DIR,
        )
        if proc.returncode != 0:
            print(f"[ВНИМАНИЕ] Не удалось установить зависимости из "
                  f"{os.path.relpath(path, BASE_DIR)} — запускаем как есть.")


def _ask_password() -> str:
    while True:
        password = getpass.getpass("Пароль (не менее 8 символов): ")
        if len(password) < MIN_PASSWORD_LENGTH:
            print(f"[ОШИБКА] Пароль слишком короткий (нужно {MIN_PASSWORD_LENGTH}+).")
            continue
        if password != getpass.getpass("Повторите пароль: "):
            print("[ОШИБКА] Пароли не совпадают.")
            continue
        return password


def ensure_admin(requested_login: str = "") -> None:
    """Создаёт первого администратора, если в БД ни одного нет."""
    from webapp.db import (connect, count_admins, create_user, default_db_path,
                           init_db)

    db_path = os.environ.get("WEBAPP_DB") or default_db_path()
    init_db(db_path)
    conn = connect(db_path)
    try:
        admins = count_admins(conn)
    finally:
        conn.close()

    if admins:
        if requested_login:
            print(f"Администраторов уже {admins} — создание «{requested_login}» пропущено.")
        return

    if requested_login:
        username = requested_login.strip()
    elif os.environ.get("WEBAPP_ADMIN_PASSWORD"):
        username = "admin"
    else:
        print("\nАктивных администраторов нет. Публичной регистрации нет,")
        print("поэтому первый администратор создаётся только вручную.")
        answer = input("Создать администратора сейчас? [Д/н]: ").strip().lower()
        if answer in ("н", "n", "нет", "no"):
            print("[ВНИМАНИЕ] Без администратора вход в систему невозможен.")
            print("            Позже: python -m webapp.init_admin admin")
            return
        username = input("Логин администратора [admin]: ").strip() or "admin"

    env_password = os.environ.get("WEBAPP_ADMIN_PASSWORD", "")
    password = env_password if env_password else _ask_password()
    if not env_password and len(password) < MIN_PASSWORD_LENGTH:
        print("[ОШИБКА] Пароль слишком короткий.")
        return

    conn = connect(db_path)
    try:
        create_user(conn, username=username, password=password, role="admin",
                    full_name="Администратор", group_code="АДМИН",
                    created_by="launcher")
    except sqlite3.IntegrityError:
        print(f"[ОШИБКА] Пользователь «{username}» уже существует.")
        return
    finally:
        conn.close()
    print(f"Администратор «{username}» создан.")


def open_browser(url: str) -> None:
    """Открывает страницу входа чуть позже, когда сервер уже слушает порт."""
    def _open():
        try:
            webbrowser.open(url)
        except Exception:  # браузер может быть не настроен — не мешаем серверу
            pass

    threading.Timer(1.0, _open).start()


def main(argv=None) -> int:
    try:
        args = parse_args(argv)
    except ValueError:
        print("[ОШИБКА] WEBAPP_PORT должен быть числом (например, 5000).")
        return 1
    if not 1 <= args.port <= 65535:
        print("[ОШИБКА] Порт должен быть в диапазоне 1..65535.")
        return 1

    print("=" * 60)
    print("  Веб-интерфейс системы психологической диагностики")
    print("=" * 60)
    install_requirements(args.skip_install)

    # Импорт после установки зависимостей: до этого Flask может быть ещё нет.
    from webapp.app import create_app

    ensure_admin(args.init_admin)
    app = create_app()

    host = args.host
    url_host = "127.0.0.1" if host in ("0.0.0.0", "::") else host
    url = f"http://{url_host}:{args.port}/login"
    print(f"\nСервер запущен: {url}")
    print("Остановка: Ctrl+C (в окне запускатора)\n")
    if not args.no_browser:
        open_browser(url)

    try:
        app.run(host=host, port=args.port, debug=False, use_reloader=False)
    except KeyboardInterrupt:
        print("\nСервер остановлен.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
