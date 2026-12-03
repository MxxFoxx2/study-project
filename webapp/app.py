"""Веб-приложение: вход по логину и админ-панель управления пользователями.

Публичной регистрации нет в принципе: единственный способ создать учётную
запись — форма в админ-панели `/admin/users` (или CLI `init_admin.py` для
первого администратора).
"""

import hmac
import json
import re
import sqlite3
from datetime import datetime
from functools import wraps
from pathlib import Path

from flask import (
    Flask, abort, current_app, flash, g, redirect, render_template, request,
    send_file, session, url_for,
)

from survey_engine.methodology_blocks.methodology_docs import (
    MANUAL_CRITERIA, MANUAL_KEYS,
)
from survey_engine.formatting import human_datetime, status_label
from survey_engine.levels import level_class
from survey_engine.validation import is_valid_group, normalize_group

from .db import (
    connect, count_admins, create_progress, create_user, default_db_path,
    delete_user, edit_progress, get_manual_assessment, get_progress, get_user,
    get_user_by_username, init_db, list_users, save_manual_assessment,
    set_active, update_progress,
)
from .security import load_secret_key, new_csrf_token, verify_password
from . import survey as survey_module

USERNAME_RE = re.compile(r"[A-Za-z0-9_.-]{3,32}")
CATEGORY_LABELS = {
    "formed": "сформирована",
    "partial": "частично сформирована",
    "not_formed": "несформирована",
}


def parse_m15_assessment(form):
    """Читает баллы и категории M15, собирая ошибки для формы."""
    scores = {}
    errors = []
    for task, items in MANUAL_CRITERIA.items():
        values = []
        for i, (_, maximum) in enumerate(items):
            raw = form.get(f"c_{task}_{i}", "").strip()
            try:
                value = int(raw)
            except ValueError:
                errors.append(f"Задание {task}, критерий {i + 1}: введите число.")
                value = 0
            else:
                if not 0 <= value <= maximum:
                    errors.append(f"Задание {task}, критерий {i + 1}: от 0 до {maximum}.")
                    value = 0
            values.append(value)
        scores[str(task)] = values

    categories = {}
    for cat_id, _tasks, _description in MANUAL_KEYS[15]["categories"]:
        value = form.get(f"cat_{cat_id}", "")
        if value and value not in CATEGORY_LABELS:
            errors.append(f"Категория {cat_id}: неизвестная оценка.")
            value = ""
        categories[str(cat_id)] = value
    return scores, categories, errors


def send_survey_export(progress, username, kind):
    """Отдаёт выгрузку завершённого опроса из каталога результатов."""
    if kind not in ("results", "portrait") or progress is None:
        abort(404)
    if progress["status"] != "completed":
        abort(404)
    summary = json.loads(progress["summary"] or "{}")
    base = survey_module.results_dir().resolve()
    target = Path(summary.get(f"{kind}_path", "") or str(base)).resolve()
    if target.parent != base or not target.is_file():
        abort(404)
    return send_file(str(target), as_attachment=True,
                     download_name=f"{username}_{kind}.xlsx")


def create_app(db_path: str = "", secret_key: str = "", testing: bool = False) -> Flask:
    """Создаёт и настраивает Flask-приложение."""
    app = Flask(__name__)
    app.config.update(
        DB_PATH=db_path or default_db_path(),
        SECRET_KEY=secret_key or load_secret_key(),
        TESTING=testing,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
    )
    init_db(app.config["DB_PATH"])

    # Уровень выраженности — общая категория для старых и новых сводок:
    # даже если summary сохранён до появления поля level, фильтр вычислит
    # категорию из текста интерпретации.
    app.jinja_env.filters["level_class"] = level_class
    app.jinja_env.filters["status_label"] = status_label
    app.jinja_env.filters["human_datetime"] = human_datetime

    # ------------------------------------------------------------ БД / CSRF

    def get_db() -> sqlite3.Connection:
        if "db" not in g:
            g.db = connect(app.config["DB_PATH"])
        return g.db

    @app.teardown_appcontext
    def close_db(_exc=None) -> None:
        conn = g.pop("db", None)
        if conn is not None:
            conn.close()

    @app.before_request
    def protect_posts() -> None:
        if "csrf_token" not in session:
            session["csrf_token"] = new_csrf_token()
        if request.method == "POST":
            sent = request.form.get("csrf_token", "")
            expected = session.get("csrf_token", "")
            if not expected or not hmac.compare_digest(expected, sent):
                abort(400, "Недействительный CSRF-токен. Обновите страницу.")

    @app.context_processor
    def inject_csrf() -> dict:
        return {
            "csrf_token": session.get("csrf_token", ""),
            "viewer": current_user(),
            "theme": session.get("theme", "light"),
        }

    # ------------------------------------------------------------ авторизация

    def current_user():
        user_id = session.get("user_id")
        if not user_id:
            return None
        return get_user(get_db(), user_id)

    def login_required(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if current_user() is None:
                return redirect(url_for("login"))
            return view(*args, **kwargs)
        return wrapped

    def role_required(role: str):
        def decorator(view):
            @wraps(view)
            def wrapped(*args, **kwargs):
                user = current_user()
                if user is None:
                    return redirect(url_for("login"))
                if not user["is_active"] or user["role"] != role:
                    abort(403)
                return view(*args, **kwargs)
            return wrapped
        return decorator

    admin_required = role_required("admin")
    student_required = role_required("student")

    # ------------------------------------------------------------ маршруты

    @app.route("/theme", methods=["POST"])
    def toggle_theme():
        """Переключает светлую/тёмную тему и возвращает на ту же страницу."""
        session["theme"] = "dark" if request.form.get("theme") == "dark" else "light"
        target = request.form.get("next", "")
        if not target.startswith("/") or target.startswith("//"):
            target = url_for("index")
        return redirect(target)

    @app.route("/")
    def index():
        user = current_user()
        if user is None:
            return redirect(url_for("login"))
        if user["role"] == "admin":
            return redirect(url_for("admin_users"))
        return redirect(url_for("student_home"))

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if current_user() is not None:
            return redirect(url_for("index"))
        error = ""
        if request.method == "POST":
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            user = get_user_by_username(get_db(), username)
            if user and user["is_active"] and verify_password(
                    password, user["password_hash"]):
                session.clear()
                session["user_id"] = user["id"]
                session["csrf_token"] = new_csrf_token()
                flash("Вы вошли в систему.", "ok")
                target = "admin_users" if user["role"] == "admin" else "student_home"
                return redirect(url_for(target))
            error = "Неверный логин или пароль."
        return render_template("login.html", error=error)

    @app.route("/logout", methods=["POST"])
    @login_required
    def logout():
        session.clear()
        flash("Вы вышли из системы.", "ok")
        return redirect(url_for("login"))

    @app.route("/admin/users", methods=["GET", "POST"])
    @admin_required
    def admin_users():
        conn = get_db()
        error = ""
        if request.method == "POST":
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            full_name = request.form.get("full_name", "").strip()
            group_code = normalize_group(request.form.get("group_code", ""))
            role = request.form.get("role", "student")

            if not USERNAME_RE.fullmatch(username):
                error = "Логин: от 3 до 32 символов — латинские буквы, цифры, точка, подчёркивание или дефис."
            elif len(password) < 8:
                error = "Пароль должен содержать не менее 8 символов."
            elif not full_name:
                error = "Укажите ФИО пользователя."
            elif not is_valid_group(group_code):
                error = "Группа должна быть в формате ИС-25-21С."
            elif role not in ("student", "admin"):
                error = "Неизвестная роль пользователя."
            else:
                try:
                    create_user(
                        conn, username=username, password=password, role=role,
                        full_name=full_name, group_code=group_code,
                        created_by=current_user()["username"],
                    )
                    flash(f"Пользователь «{username}» добавлен.", "ok")
                    return redirect(url_for("admin_users"))
                except sqlite3.IntegrityError:
                    error = "Пользователь с таким логином уже существует."

        return render_template(
            "admin.html", users=list_users(conn), error=error,
            admins=count_admins(conn),
        )

    @app.route("/admin/users/<int:user_id>/toggle", methods=["POST"])
    @admin_required
    def toggle_user(user_id: int):
        target = get_user(get_db(), user_id)
        if target is None:
            abort(404)
        me = current_user()
        if target["id"] == me["id"]:
            flash("Нельзя отключить собственную учётную запись.", "bad")
        elif (target["role"] == "admin" and target["is_active"]
              and count_admins(get_db()) <= 1):
            flash("Нельзя отключить последнего администратора.", "bad")
        else:
            set_active(get_db(), user_id, not target["is_active"])
            state = "включена" if not target["is_active"] else "отключена"
            flash(f"Учётная запись «{target['username']}» {state}.", "ok")
        return redirect(url_for("admin_users"))

    @app.route("/admin/users/<int:user_id>/delete", methods=["POST"])
    @admin_required
    def remove_user(user_id: int):
        target = get_user(get_db(), user_id)
        if target is None:
            abort(404)
        me = current_user()
        if target["id"] == me["id"]:
            flash("Нельзя удалить собственную учётную запись.", "bad")
        elif (target["role"] == "admin" and target["is_active"]
              and count_admins(get_db()) <= 1):
            flash("Нельзя удалить последнего администратора.", "bad")
        else:
            delete_user(get_db(), user_id)
            flash(f"Пользователь «{target['username']}» удалён.", "ok")
        return redirect(url_for("admin_users"))

    @app.route("/student")
    @student_required
    def student_home():
        progress = get_progress(get_db(), current_user()["id"])
        completed = bool(progress and progress["status"] == "completed")
        return render_template("student.html", user=current_user(),
                               survey_completed=completed,
                               survey_started=bool(progress) and not completed)

    # ------------------------------------------------------------ опросник

    @app.route("/survey")
    @student_required
    def survey_start():
        progress = get_progress(get_db(), current_user()["id"])
        if progress and progress["status"] == "completed":
            return render_template(
                "survey_result.html",
                summary=json.loads(progress["summary"] or "{}"),
            )
        return render_template(
            "survey_intro.html", questions=survey_module.question_count())

    @app.route("/survey/file/<kind>")
    @student_required
    def survey_file(kind):
        user = current_user()
        progress = get_progress(get_db(), user["id"])
        return send_survey_export(progress, user["username"], kind)

    @app.route("/survey/start", methods=["POST"])
    @student_required
    def survey_begin():
        conn = get_db()
        user_id = current_user()["id"]
        if create_progress(conn, user_id):
            flash("Опрос начат. Перед каждой методикой появится инструкция.", "ok")
        else:
            progress = get_progress(conn, user_id)
            if progress and progress["status"] == "completed":
                return redirect(url_for("survey_start"))
        return redirect(url_for("survey_step"))

    @app.route("/survey/step")
    @student_required
    def survey_step():
        progress = get_progress(get_db(), current_user()["id"])
        if progress is None or progress["status"] == "completed":
            return redirect(url_for("survey_start"))
        steps = survey_module.get_steps()
        index = progress["step"]
        if index >= len(steps):
            return redirect(url_for("survey_start"))
        step = steps[index]
        done = survey_module.questions_before(steps, index)
        percent = survey_module.question_percent(
            done + 1 if step["kind"] == "question" else done)
        total = survey_module.question_count()
        answers = json.loads(progress["answers"] or "{}")
        if step["kind"] == "instruction":
            return render_template(
                "survey_instruction.html", step=step, index=index,
                number=done, total=total, percent=percent, saved_count=len(answers),
            )
        return render_template(
            "survey_question.html", step=step, index=index,
            number=done + 1, total=total,
            saved=answers.get(str(step["question_id"]), ""),
            percent=percent, saved_count=len(answers),
        )

    @app.route("/survey/next", methods=["POST"])
    @student_required
    def survey_next():
        """Переход от инструкции к первому вопросу методики."""
        steps = survey_module.get_steps()
        conn = get_db()
        user_id = current_user()["id"]
        with edit_progress(conn, user_id) as progress:
            if progress is None or progress["status"] == "completed":
                return redirect(url_for("survey_start"))
            step = steps[progress["step"]]
            if step["kind"] != "instruction":
                abort(400)
            update_progress(conn, user_id, step=progress["step"] + 1)
        return redirect(url_for("survey_step"))

    @app.route("/survey/answer", methods=["POST"])
    @student_required
    def survey_answer():
        user = current_user()
        user_id = user["id"]
        question_id = request.form.get("question_id")
        raw = request.form.get("answer", "").strip()
        steps = survey_module.get_steps()
        conn = get_db()
        with edit_progress(conn, user_id) as progress:
            if progress is None or progress["status"] == "completed":
                return redirect(url_for("survey_start"))
            index = progress["step"]
            if not 0 <= index < len(steps):
                return redirect(url_for("survey_start"))
            step = steps[index]
            if step["kind"] != "question" or question_id != str(step["question_id"]):
                flash("Этот вопрос уже сменился. Открыт текущий шаг опроса.", "bad")
                return redirect(url_for("survey_step"))
            answers = json.loads(progress["answers"] or "{}")
            try:
                canonical = survey_module.validate_answer(raw, step)
            except ValueError as exc:
                number = survey_module.questions_before(steps, index) + 1
                return render_template(
                    "survey_question.html", step=step, index=index,
                    number=number, total=survey_module.question_count(),
                    saved=raw, error=str(exc), saved_count=len(answers),
                    percent=survey_module.question_percent(number),
                )

            answers[question_id] = canonical
            next_index = index + 1
            if next_index < len(steps):
                update_progress(conn, user_id, step=next_index, answers=answers)
                return redirect(url_for("survey_step"))

            result = survey_module.finish_survey(dict(user), answers)
            summary = result["summary"]
            update_progress(
                conn, user_id, step=next_index, answers=answers,
                status="completed", completed_at=datetime.now().isoformat(sep=" "),
                session_id=result["session_id"], summary=summary,
                results_path=summary["results_path"],
                portrait_path=summary["portrait_path"],
            )
        flash("Опрос завершён, результаты и портрет сохранены.", "ok")
        return redirect(url_for("survey_start"))

    @app.route("/survey/back", methods=["POST"])
    @student_required
    def survey_back():
        conn = get_db()
        user_id = current_user()["id"]
        with edit_progress(conn, user_id) as progress:
            if progress is None or progress["status"] == "completed":
                return redirect(url_for("survey_start"))
            update_progress(conn, user_id, step=max(0, progress["step"] - 1))
        return redirect(url_for("survey_step"))

    # ----------------------------------------------- результаты для психолога

    @app.route("/admin/results")
    @admin_required
    def admin_results():
        conn = get_db()
        rows = []
        for user in list_users(conn):
            if user["role"] != "student":
                continue
            progress = get_progress(conn, user["id"])
            assessment = get_manual_assessment(conn, user["id"])
            rows.append({
                "id": user["id"],
                "username": user["username"],
                "full_name": user["full_name"],
                "group_code": user["group_code"],
                "status": progress["status"] if progress else "not_started",
                "completed_at": progress["completed_at"] if progress else "",
                "manual_total": assessment["total"] if assessment else None,
            })
        rows.sort(key=lambda row: (row["group_code"], row["username"].lower()))
        completed = sum(1 for row in rows if row["status"] == "completed")
        assessed = sum(1 for row in rows if row["manual_total"] is not None)
        groups = sorted({row["group_code"] for row in rows if row["group_code"]})
        return render_template("admin_results.html", rows=rows,
                               completed=completed, assessed=assessed,
                               groups=groups)

    @app.route("/admin/results/matrix")
    @admin_required
    def admin_matrix():
        from . import matrix as matrix_module

        canonical, codes, rows, warnings = matrix_module.build_matrix(
            current_app.config.get("DB_PATH", ""))
        matrix_module.write_files(
            str(survey_module.results_dir()), canonical, codes, rows, warnings)
        groups = sorted({row["Группа"] for row in rows if row["Группа"]})
        return render_template(
            "admin_matrix.html", canonical=canonical, codes=codes, rows=rows,
            warnings=warnings, groups=groups,
        )

    @app.route("/admin/results/matrix/file/<kind>")
    @admin_required
    def admin_matrix_file(kind):
        files = {
            "xlsx": "scales_matrix.xlsx",
            "csv": "scales_matrix.csv",
            "legend": "matrix_legend.csv",
        }
        if kind not in files:
            abort(404)
        path = survey_module.results_dir() / files[kind]
        if not path.is_file():
            abort(404)
        return send_file(str(path), as_attachment=True, download_name=files[kind])

    @app.route("/admin/results/<int:user_id>", methods=["GET", "POST"])
    @admin_required
    def admin_result(user_id):
        conn = get_db()
        user = get_user(conn, user_id)
        if user is None or user["role"] != "student":
            abort(404)
        progress = get_progress(conn, user_id)
        if progress is None or progress["status"] != "completed":
            flash("Студент ещё не завершил опрос — оценивать нечего.", "bad")
            return redirect(url_for("admin_results"))

        answers = json.loads(progress["answers"] or "{}")
        summary = json.loads(progress["summary"] or "{}")
        steps = survey_module.get_steps()
        tasks = [{
            "number": step["local_index"],
            "text": step["text"],
            "answer": answers.get(str(step["question_id"]), ""),
        } for step in steps
            if step["kind"] == "question" and step["methodology_id"] == 15]
        key = MANUAL_KEYS[15]
        criteria = MANUAL_CRITERIA

        saved = get_manual_assessment(conn, user_id)
        scores = json.loads(saved["scores"]) if saved else {}
        categories = json.loads(saved["categories"]) if saved else {}
        errors = []

        if request.method == "POST":
            scores, categories, errors = parse_m15_assessment(request.form)
        total = sum(sum(values) for values in scores.values())
        if request.method == "POST" and not errors:
            save_manual_assessment(
                conn, user_id, scores=scores, categories=categories,
                total=total, updated_by=current_user()["username"],
            )
            flash(f"Ручная оценка сохранена: {total} из 46 баллов.", "ok")
            return redirect(url_for("admin_result", user_id=user_id))

        return render_template(
            "admin_result.html", user=user, progress=progress, summary=summary,
            tasks=tasks, key=key, criteria=criteria, scores=scores,
            categories=categories, total=total,
            category_labels=CATEGORY_LABELS, errors=errors,
            assessed=saved is not None,
        )

    @app.route("/admin/results/<int:user_id>/scales")
    @admin_required
    def admin_scales(user_id):
        conn = get_db()
        user = get_user(conn, user_id)
        if user is None or user["role"] != "student":
            abort(404)
        progress = get_progress(conn, user_id)
        if progress is None or progress["status"] != "completed":
            flash("Студент ещё не завершил опрос — сводки нет.", "bad")
            return redirect(url_for("admin_results"))
        return render_template(
            "admin_scales.html", user=user, progress=progress,
            summary=json.loads(progress["summary"] or "{}"),
        )

    @app.route("/admin/results/<int:user_id>/file/<kind>")
    @admin_required
    def admin_result_file(user_id, kind):
        conn = get_db()
        user = get_user(conn, user_id)
        if user is None:
            abort(404)
        return send_survey_export(get_progress(conn, user_id), user["username"], kind)

    return app
