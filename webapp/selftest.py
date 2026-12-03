"""Проверки веб-интерфейса через тестовый клиент Flask.

Запуск: python -m webapp.selftest

Ключевые требования, которые проверяются:
    * публичной регистрации не существует;
    * администратор может добавлять пользователей;
    * студент не может попасть в админ-панель;
    * все изменяющие запросы защищены CSRF-токеном.
"""

import os
import re
import sys
import tempfile
from pathlib import Path

RESULTS = []


def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond), detail))
    print(f"{'OK  ' if cond else 'FAIL'} {name}" + (f" :: {detail}" if detail else ""))


def token_from(response):
    match = re.search(r'name="csrf_token" value="([^"]+)"',
                      response.get_data(as_text=True))
    return match.group(1) if match else ""


def question_id_from(response):
    match = re.search(r'name="question_id" value="([^"]+)"',
                      response.get_data(as_text=True))
    return match.group(1) if match else ""


def get_token(client, path):
    return token_from(client.get(path))


def user_count(db_path, role=""):
    from .db import connect

    conn = connect(db_path)
    try:
        if role:
            row = conn.execute(
                "SELECT COUNT(*) AS n FROM users WHERE role = ?", (role,)
            ).fetchone()
        else:
            row = conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()
        return int(row["n"])
    finally:
        conn.close()


def user_row(db_path, username):
    from .db import connect, get_user_by_username

    conn = connect(db_path)
    try:
        return get_user_by_username(conn, username)
    finally:
        conn.close()


def main() -> int:
    from .app import create_app
    from .db import connect, create_user, get_progress
    from .security import verify_password

    print("=== SELFTEST веб-интерфейса ===\n")
    with tempfile.TemporaryDirectory() as tmp:
        db_path = os.path.join(tmp, "users.sqlite3")
        app = create_app(db_path=db_path, secret_key="selftest-key", testing=True)

        conn = connect(db_path)
        create_user(conn, username="admin", password="Admin123!",
                    role="admin", full_name="Администратор",
                    group_code="АДМИН", created_by="cli")
        conn.close()

        client = app.test_client()

        # 1. Регистрации как публичной страницы нет.
        reg = client.get("/register")
        check("нет публичной страницы /register", reg.status_code == 404,
              str(reg.status_code))
        login_page = client.get("/login")
        html = login_page.get_data(as_text=True)
        check("на странице входа нет ссылки на регистрацию",
              login_page.status_code == 200
              and 'href="/register"' not in html
              and "не предусмотрена" in html)
        check("форма входа содержит CSRF-токен", bool(token_from(login_page)))

        # Тема: переключатель меняет атрибут на странице и сохраняется.
        dark = client.post("/theme", data={
            "theme": "dark", "next": "/login",
            "csrf_token": get_token(client, "/login"),
        })
        check("тёмная тема включается",
              dark.status_code == 302
              and 'data-theme="dark"' in client.get("/login").get_data(as_text=True))
        client.post("/theme", data={
            "theme": "light", "next": "/login",
            "csrf_token": get_token(client, "/login"),
        })
        check("светлая тема возвращается",
              'data-theme="light"' in client.get("/login").get_data(as_text=True))

        login_markup = login_page.get_data(as_text=True)
        check("доступная навигация: skip-link и main",
              'class="skip-link"' in login_markup and 'id="main-content"' in login_markup)

        css = (Path(__file__).with_name("static") / "style.css").read_text(encoding="utf-8")
        check("стили видимого фокуса есть", ":focus-visible" in css)
        js = (Path(__file__).with_name("static") / "filters.js").read_text(encoding="utf-8")
        check("клиентские фильтры подключены",
              "filters.js" in login_markup
              and "matrix-group" in js and "scale-search" in js)

        check("сводка шкал: цветные уровни и липкая шапка",
              ".level-low" in css and ".level-warn" in css
              and ".scales-table th {" in css and "position: sticky" in css)
        header_button_css = css.split(".topbar .link-button {", 1)
        check("кнопки в шапке контрастные в светлой теме",
              len(header_button_css) == 2
              and "background: #fff" in header_button_css[1].split("}", 1)[0])

        # 2. CSRF защищает изменяющие запросы.
        no_csrf = client.post("/login", data={
            "username": "admin", "password": "Admin123!",
        })
        check("POST без CSRF-токена отклонён", no_csrf.status_code == 400,
              str(no_csrf.status_code))

        # 3. Вход администратора.
        resp = client.post("/login", data={
            "username": "admin", "password": "Admin123!",
            "csrf_token": get_token(client, "/login"),
        })
        check("администратор вошёл и попал в панель",
              resp.status_code == 302 and resp.headers["Location"].endswith("/admin/users"),
              resp.headers.get("Location", ""))
        admin_page = client.get("/admin/users")
        check("админ-панель открывается",
              admin_page.status_code == 200
              and "Админ-панель" in admin_page.get_data(as_text=True))

        # 4. Администратор добавляет студента.
        add = client.post("/admin/users", data={
            "username": "ivanov", "password": "Student123!",
            "full_name": "Иванов Иван Иванович", "group_code": " ис-25-21с ",
            "role": "student", "csrf_token": get_token(client, "/admin/users"),
        })
        check("администратор добавил пользователя", add.status_code == 302,
              str(add.status_code))
        created = user_row(db_path, "ivanov")
        check("студент сохранён в БД",
              created is not None and created["role"] == "student",
              str(dict(created) if created else None))
        check("группа приведена к формату ИС-25-21С",
              created is not None and created["group_code"] == "ИС-25-21С",
              created["group_code"] if created else "")
        check("пароль хранится хэшем, а не открытым текстом",
              created is not None
              and "Student123!" not in created["password_hash"]
              and verify_password("Student123!", created["password_hash"]))
        check("в таблице пользователей появилась новая строка",
              user_count(db_path) == 2, str(user_count(db_path)))
        pending_results = client.get("/admin/results").get_data(as_text=True)
        check("психолог: у незавершённого опроса есть статус без ссылки на результаты",
              "Иванов Иван Иванович" in pending_results
              and f'href="/admin/results/{created["id"]}"' not in pending_results)

        # 5. Некорректный формат группы не создаёт пользователя.
        bad_group = client.post("/admin/users", data={
            "username": "badgroup", "password": "Student123!",
            "full_name": "Проверка", "group_code": "ПС-41",
            "role": "student", "csrf_token": get_token(client, "/admin/users"),
        })
        body = bad_group.get_data(as_text=True)
        check("неверный формат группы отклонён",
              bad_group.status_code == 200 and "формате ИС-25-21С" in body)
        check("отклонённый пользователь не попал в БД",
              user_count(db_path) == 2, str(user_count(db_path)))

        # 6. Неверный пароль не пускает в систему.
        client.post("/logout", data={"csrf_token": get_token(client, "/admin/users")})
        wrong = client.post("/login", data={
            "username": "admin", "password": "wrong",
            "csrf_token": get_token(client, "/login"),
        })
        check("неверный пароль отклонён",
              wrong.status_code == 200 and "Неверный логин или пароль" in wrong.get_data(as_text=True))

        # 7. Студент видит только свой кабинет.
        student_login = client.post("/login", data={
            "username": "ivanov", "password": "Student123!",
            "csrf_token": get_token(client, "/login"),
        })
        check("студент вошёл в систему",
              student_login.status_code == 302
              and student_login.headers["Location"].endswith("/student"),
              student_login.headers.get("Location", ""))
        student_page = client.get("/student")
        check("кабинет студента открывается",
              student_page.status_code == 200
              and "Иванов Иван Иванович" in student_page.get_data(as_text=True))
        forbidden = client.get("/admin/users")
        check("студент не имеет доступа к админ-панели",
              forbidden.status_code == 403, str(forbidden.status_code))
        forbidden_results = client.get("/admin/results")
        check("студент не имеет доступа к результатам других",
              forbidden_results.status_code == 403,
              str(forbidden_results.status_code))
        forbidden_scales = client.get("/admin/results/1/scales")
        check("студент не имеет доступа к сводке шкал",
              forbidden_scales.status_code == 403,
              str(forbidden_scales.status_code))
        forbidden_matrix = client.get("/admin/results/matrix")
        check("студент не имеет доступа к матрице шкал",
              forbidden_matrix.status_code == 403,
              str(forbidden_matrix.status_code))

        # 7b. Студент проходит весь опросник через веб.
        import json as _json
        from . import survey as survey_mod

        steps = survey_mod.get_steps()
        check("опросник: 20 инструкций и 491 вопрос",
              sum(1 for s in steps if s["kind"] == "instruction") == 20
              and sum(1 for s in steps if s["kind"] == "question") == 491)

        intro_html = client.get("/survey").get_data(as_text=True)
        check("опрос: на старте есть оценка времени и число вопросов",
              "30–45 минут" in intro_html and "491" in intro_html
              and "инструкция — она не считается за вопрос" in intro_html)

        start_form = {"csrf_token": get_token(client, "/survey")}
        started = client.post("/survey/start", data=start_form)
        check("опрос: старт", started.status_code == 302)
        first_page = client.get("/survey/step")
        first_html = first_page.get_data(as_text=True)
        number_re = re.compile(r"\b[МM]\s*\d+\b|\bметодик[а-яё]*\s*(?:№\s*)?\d+", re.I)
        check("опрос: первая страница — инструкция без номера методики",
              "Инструкция" in first_html and not number_re.search(first_html))

        client.post("/survey/next", data={"csrf_token": token_from(first_page)})
        question_page = client.get("/survey/step")
        first_question_html = question_page.get_data(as_text=True)
        check("опрос: показан первый вопрос",
              "Ответить" in first_question_html)
        check("опрос: подсказка формата у поля ответа",
              "Формат ответа:" in first_question_html)
        check("опрос: инструкции не входят в счётчик вопросов",
              "Вопрос 1 из 30" in first_question_html
              and "Шаг 1 из 491" in first_question_html
              and "511" not in first_question_html)
        check("опрос: процент считается по вопросам",
              "0,2%" in first_question_html)

        def answer_for(step):
            return "текст" if step["free_text"] else step["choices"][0]["value"]

        first_answer = answer_for(steps[1])
        first_form = {
            "answer": first_answer,
            "csrf_token": token_from(question_page),
            "question_id": question_id_from(question_page),
        }
        answered = client.post("/survey/answer", data=first_form)
        check("опрос: ответ принят", answered.status_code == 302)
        check("опрос: после отправки виден счётчик сохранённых ответов",
              "Сохранено ответов: 1" in client.get("/survey/step").get_data(as_text=True)
              and "Сохранено ответов:" not in first_question_html)

        replay = client.post("/survey/answer", data=first_form, follow_redirects=True)
        conn = connect(db_path)
        after_replay = get_progress(conn, created["id"])
        conn.close()
        check("опрос: ответ из старой формы не сохраняется к следующему вопросу",
              "Этот вопрос уже сменился" in replay.get_data(as_text=True)
              and after_replay["step"] == 2
              and _json.loads(after_replay["answers"]) == {
                  str(steps[1]["question_id"]): survey_mod.validate_answer(first_answer, steps[1]),
              })

        resumed = client.post("/survey/start", data=start_form)
        conn = connect(db_path)
        after_restart = get_progress(conn, created["id"])
        conn.close()
        check("опрос: повторный старт открывает текущий шаг и сохраняет ответы",
              resumed.status_code == 302 and resumed.location.endswith("/survey/step")
              and dict(after_restart) == dict(after_replay))

        back = client.post("/survey/back", data={
            "csrf_token": get_token(client, "/survey/step"),
        })
        back_page = client.get("/survey/step")
        conn = connect(db_path)
        after_back = get_progress(conn, created["id"])
        conn.close()
        check("опрос: «назад» вернул на предыдущий шаг",
              back.status_code == 302 and after_back["step"] == 1,
              str(after_back["step"]))
        client.post("/survey/answer", data={
            "answer": first_answer,
            "csrf_token": token_from(back_page),
            "question_id": question_id_from(back_page),
        })

        bad_instructions = 0
        failed_step = None
        for index in range(2, len(steps)):
            page = client.get("/survey/step")
            step = steps[index]
            html = page.get_data(as_text=True)
            if (step["kind"] == "question"
                    and step["methodology_id"] == 15
                    and step["local_index"] == 1):
                check("опрос: M15 напоминает про обоснование и под-пункты",
                      "Обоснование обязательно" in html and "а)" in html)
            if step["kind"] == "instruction":
                if "Инструкция" not in html or number_re.search(html):
                    bad_instructions += 1
                response = client.post("/survey/next", data={
                    "csrf_token": token_from(page),
                })
            else:
                response = client.post("/survey/answer", data={
                    "answer": answer_for(step),
                    "csrf_token": token_from(page),
                    "question_id": question_id_from(page),
                })
            if response.status_code != 302:
                failed_step = (index, response.status_code)
                break
        check("опрос: все шаги пройдены", failed_step is None, str(failed_step))
        check("опрос: инструкции без номеров методик", bad_instructions == 0,
              str(bad_instructions))

        conn = connect(db_path)
        progress = get_progress(conn, created["id"])
        conn.close()
        check("опрос: прогресс завершён", progress["status"] == "completed")
        completed_restart = client.post("/survey/start", data=start_form)
        conn = connect(db_path)
        after_completed_restart = get_progress(conn, created["id"])
        conn.close()
        check("опрос: повторный старт после завершения открывает результат",
              completed_restart.status_code == 302
              and completed_restart.location.endswith("/survey")
              and dict(after_completed_restart) == dict(progress))
        saved_answers = _json.loads(progress["answers"])
        check("опрос: сохранено 491 ответ", len(saved_answers) == 491,
              str(len(saved_answers)))
        questions = survey_mod.questions_by_id()
        check("опрос: сессия сохранена с каноническими ответами на все вопросы",
              bool(progress["session_id"])
              and saved_answers.keys() == {str(qid) for qid in questions}
              and all(survey_mod.validate_answer(saved_answers[str(qid)], step)
                      == saved_answers[str(qid)] for qid, step in questions.items()))
        summary = _json.loads(progress["summary"])
        check("опрос: сводка содержит 129 шкал", len(summary["scales"]) == 129,
              str(len(summary["scales"])))
        check("опрос: у каждой шкалы 3 варианта вывода",
              all(len(s.get("variants", [])) == 3 for s in summary["scales"]))
        check("опрос: Excel-файлы созданы",
              os.path.getsize(summary["results_path"]) > 0
              and os.path.getsize(summary["portrait_path"]) > 0)

        from openpyxl import load_workbook
        book = load_workbook(summary["results_path"], read_only=True)
        answer_rows = list(book["Ответы"].values)
        book.close()
        book = load_workbook(summary["results_path"])
        scale_sheet = book["Шкалы"]
        level_col = list(scale_sheet.values)[0].index("Интерпретация") + 1
        colored = sum(1 for row in range(2, scale_sheet.max_row + 1)
                      if scale_sheet.cell(row=row, column=level_col).fill.fill_type == "solid")
        all_headers = [cell.value for ws in book.worksheets
                       for cell in ws[1] if cell.value]
        book.close()
        check("опрос: уровни в Excel подсвечены", colored > 0, str(colored))
        check("опрос: в Excel нет шаблонных выводов и служебных колонок",
              not {"Вывод", "Время", "ID вопроса", "Тип ответа",
                   "Валиден", "Пропущен", "ID шкалы"} & set(all_headers)
              and "ID сессии" not in all_headers,
              str(all_headers[:12]))
        question_col = answer_rows[0].index("Вопрос")
        method_col = answer_rows[0].index("Методика")
        score_col = answer_rows[0].index("Балл")
        keyed_scores = [row[score_col] for row in answer_rows[1:]
                        if row[method_col] in ("Оценка особенностей личности",
                                               "Методика СО")
                        and row[score_col] not in (0, None, "")]
        check("опрос: баллы ответов учитывают ключи совпадения",
              len(keyed_scores) > 0, str(len(keyed_scores)))
        check("опрос: Excel содержит 491 ответ с текстами вопросов",
              len(answer_rows) == 492
              and all(row[question_col] for row in answer_rows[1:]),
              str(len(answer_rows)))
        result_page = client.get("/survey")
        result_html = result_page.get_data(as_text=True)
        check("страница результатов открывается",
              "Результаты опроса" in result_html
              and "Сохранено ответов: <strong>491</strong>" in result_html
              and "Рассчитано шкал: <strong>129</strong>" in result_html)
        check("результаты: две выгрузки Excel с пояснениями",
              "/survey/file/results" in result_html
              and "/survey/file/portrait" in result_html
              and "Вопросы, ваши ответы и баллы за них." in result_html
              and "Сводка баллов, уровней и пояснений по шкалам." in result_html)
        check("результаты: шкалы сгруппированы по спектрам",
              result_html.count("шкал</span>") >= 9,
              str(result_html.count("шкал</span>")))
        student_download = client.get("/survey/file/results")
        check("результаты: студент скачивает свои ответы",
              student_download.status_code == 200
              and "attachment" in student_download.headers.get("Content-Disposition", "")
              and student_download.data[:2] == b"PK")
        student_download.close()

        from .db import update_progress
        conn = connect(db_path)
        original_summary = get_progress(conn, created["id"])["summary"]
        broken_summary = _json.loads(original_summary)
        broken_summary["problems"] = ["тест: сбой тематического блока"]
        with conn:
            update_progress(conn, created["id"], summary=broken_summary)
        conn.close()
        problem_html = client.get("/survey").get_data(as_text=True)
        check("результаты: сообщение о сбое блока показано",
              "Замечания к обработке" in problem_html
              and "тест: сбой тематического блока" in problem_html)
        conn = connect(db_path)
        with conn:
            update_progress(conn, created["id"], summary=original_summary)
        conn.close()

        client.post("/logout", data={"csrf_token": get_token(client, "/student")})

        # 7c. Рабочее место психолога: список, выгрузка и ручная оценка M15.
        from survey_engine.methodology_blocks.methodology_docs import (
            MANUAL_CRITERIA,
        )
        from .db import get_manual_assessment

        client.post("/login", data={
            "username": "admin", "password": "Admin123!",
            "csrf_token": get_token(client, "/login"),
        })
        admin_menu = client.get("/admin/users").get_data(as_text=True)
        check("админ-панель ведёт к результатам",
              "/admin/results" in admin_menu)
        matrix_page = client.get("/admin/results/matrix")
        matrix_html = matrix_page.get_data(as_text=True)
        check("психолог: матрица шкал в приложении",
              matrix_page.status_code == 200
              and "Сводная матрица шкал" in matrix_html
              and "Оценка особенностей личности" in matrix_html
              and "Иванов Иван Иванович" in matrix_html,
              f"{matrix_page.status_code}, кодов нет={'M01_S01' not in matrix_html}")
        check("психолог: в матрице названия, а не коды SPSS",
              "Оценка особенностей личности" in matrix_html
              and "M01_S01" not in matrix_html)

        check("психолог: матрица фильтруется по группе и уровню",
              'id="matrix-group"' in matrix_html
              and 'id="matrix-search"' in matrix_html
              and 'id="matrix-level"' in matrix_html
              and "data-levels=" in matrix_html
              and "mx-low" in matrix_html)

        matrix_csv = client.get("/admin/results/matrix/file/csv")
        check("психолог: CSV матрицы скачивается",
              matrix_csv.status_code == 200
              and "attachment" in matrix_csv.headers.get("Content-Disposition", "")
              and b"login;" in matrix_csv.data
              and b"M01_S01" in matrix_csv.data)
        matrix_csv.close()
        legend_csv = client.get("/admin/results/matrix/file/legend")
        check("психолог: легенда кодов скачивается",
              legend_csv.status_code == 200
              and b"M01_S01" in legend_csv.data
              and "Оценка особенностей личности".encode("utf-8") in legend_csv.data)
        legend_csv.close()
        check("психолог: со списка есть ссылка на матрицу",
              "/admin/results/matrix" in client.get("/admin/results").get_data(as_text=True))
        results_page = client.get("/admin/results")
        results_html = results_page.get_data(as_text=True)
        check("психолог: список студентов открывается",
              results_page.status_code == 200
              and "Иванов Иван Иванович" in results_html
              and "Результаты студентов" in results_html,
              f"{results_page.status_code}, "
              f"{'Иванов' in results_html}, {'Результаты студентов' in results_html}")
        psy_id = user_row(db_path, "ivanov")["id"]
        check("психолог: завершённый опрос можно открыть из списка",
              f'href="/admin/results/{psy_id}">Открыть результаты</a>' in results_html)
        detail = client.get(f"/admin/results/{psy_id}")
        detail_html = detail.get_data(as_text=True)
        check("психолог: карточка показывает ответы M15 и ключ",
              detail.status_code == 200
              and detail_html.count('class="assessment-task"') == len(MANUAL_CRITERIA)
              and "Задание 15" in detail_html
              and "Водителя зовут так же, как и тебя" in detail_html
              and "Максимальная сумма" in detail_html,
              f"{detail.status_code}, "
              f"{'Задание 15' in detail_html}, "
              f"{'Водителя зовут' in detail_html}, "
              f"{'Максимальная сумма' in detail_html}")
        check("психолог: карточка ведёт к отдельной сводке шкал",
              f"/admin/results/{psy_id}/scales" in detail_html
              and "Открыть сводку по шкалам" in detail_html)
        check("психолог: список фильтруется по группе",
              'id="result-group"' in results_html
              and 'id="result-search"' in results_html
              and "data-student-rows" in results_html)

        scales_page = client.get(f"/admin/results/{psy_id}/scales")
        scales_html = scales_page.get_data(as_text=True)
        check("психолог: сводка шкал на отдельной странице",
              scales_page.status_code == 200
              and "Сводка по шкалам" in scales_html
              and "К оценке M15" in scales_html
              and scales_html.count("data-level=") >= 129,
              f"{scales_page.status_code}, строк={scales_html.count('data-level=')}")

        check("страницы: статусы и даты человекочитаемы",
              "завершён" in scales_html and ">completed<" not in scales_html
              and "T14:" not in scales_html and "ID сессии" not in scales_html)

        check("психолог: текстовые выводы доступны на странице",
              '<details class="conclusions">' in scales_html
              and "3 варианта формулировки" in scales_html)

        check("психолог: поиск, фильтр уровня и переходы по спектрам",
              'id="scale-search"' in scales_html
              and 'id="level-filter"' in scales_html
              and "data-spectrum-link=" in scales_html
              and "data-level=" in scales_html)

        check("психолог: уровни подсвечены, основная таблица без вывода",
              "level-low" in scales_html and "level-warn" in scales_html
              and 'class="scales-table"' in scales_html
              and "<th>Вывод</th>" not in scales_html)

        download = client.get(f"/admin/results/{psy_id}/file/results")
        check("психолог: Excel с ответами скачивается",
              download.status_code == 200
              and "attachment" in download.headers.get("Content-Disposition", "")
              and download.data[:2] == b"PK")
        download.close()  # на Windows файл нельзя удалять, пока открыт ответ
        portrait_download = client.get(f"/admin/results/{psy_id}/file/portrait")
        check("психолог: портрет скачивается",
              portrait_download.status_code == 200
              and portrait_download.data[:2] == b"PK")
        portrait_download.close()
        bad_file = client.get(f"/admin/results/{psy_id}/file/secret")
        check("психолог: неизвестный тип файла отклонён", bad_file.status_code == 404)
        bad_file.close()

        form = {"csrf_token": get_token(client, f"/admin/results/{psy_id}")}
        for task, items in MANUAL_CRITERIA.items():
            for i, (_, maximum) in enumerate(items):
                form[f"c_{task}_{i}"] = str(maximum)
        for cat_id in ("1", "2", "3", "4", "5", "6"):
            form[f"cat_{cat_id}"] = "formed"
        saved = client.post(f"/admin/results/{psy_id}", data=form)
        check("психолог: оценка M15 сохранена", saved.status_code == 302,
              str(saved.status_code))
        conn = connect(db_path)
        assessment = get_manual_assessment(conn, psy_id)
        conn.close()
        check("психолог: сумма баллов равна 46",
              assessment is not None and assessment["total"] == 46,
              str(dict(assessment) if assessment else None))
        check("психолог: категории умений сохранены",
              _json.loads(assessment["categories"]) == {
                  "1": "formed", "2": "formed", "3": "formed",
                  "4": "formed", "5": "formed", "6": "formed"})
        check("психолог: итог виден на странице",
              "46 / 46" in client.get(f"/admin/results/{psy_id}").get_data(as_text=True))
        check("психолог: итог виден в списке",
              re.search(r"<td>\s*46\s*</td>",
                        client.get("/admin/results").get_data(as_text=True)) is not None)

        invalid = dict(form)
        invalid["c_1_0"] = "99"
        rejected = client.post(f"/admin/results/{psy_id}", data=invalid)
        check("психолог: баллы выше максимума отклонены",
              rejected.status_code == 200 and "от 0 до 1" in rejected.get_data(as_text=True))
        conn = connect(db_path)
        after_invalid = get_manual_assessment(conn, psy_id)
        conn.close()
        check("психолог: неверная оценка не перезаписала БД",
              after_invalid["total"] == 46)

        # 7d. Матрица шкал для статистики (без веб-сервера).
        from .matrix import META, build_matrix, write_files
        canonical, codes, matrix_rows, matrix_warnings = build_matrix(db_path)
        check("матрица: 1 респондент и 129 шкал",
              len(matrix_rows) == 1 and len(codes) == 129
              and not matrix_warnings,
              f"{len(matrix_rows)} респондентов, {len(codes)} шкал")
        check("матрица: ручная оценка M15 попала в строку",
              matrix_rows[0]["M15, баллов"] == 46,
              str(matrix_rows[0]["M15, баллов"]))
        matrix_files = write_files(tmp, canonical, codes, matrix_rows,
                                   matrix_warnings)
        check("матрица: уровни шкал сохранены для фильтра",
              bool(matrix_rows[0].get("_level_set"))
              and bool(matrix_rows[0].get("_cell_levels")))
        check("матрица: xlsx/csv/легенда записаны",
              len(matrix_files) == 3
              and all(os.path.getsize(path) > 0 for path in matrix_files))
        book = load_workbook(matrix_files[0])
        sheet = book["Матрица"]
        check("матрица: размер Excel соответствует завершённым опросам и шкалам",
              sheet.max_row == len(matrix_rows) + 1 and sheet.max_column == len(META) + 129)
        colored = sum(1 for row in range(2, sheet.max_row + 1)
                      for col in range(len(META) + 1, sheet.max_column + 1)
                      if sheet.cell(row=row, column=col).fill.fill_type == "solid")
        check("матрица: без ID сессии и листа с кодами",
              "ID сессии" not in [cell.value for cell in sheet[1]]
              and "Справочник шкал" not in book.sheetnames)
        book.close()
        check("матрица: ячейки уровней подсвечены в Excel",
              colored > 0, str(colored))
        client.post("/logout", data={"csrf_token": get_token(client, "/admin/results")})

        # 8. Отключённый пользователь не может войти.
        client.post("/login", data={
            "username": "admin", "password": "Admin123!",
            "csrf_token": get_token(client, "/login"),
        })
        student_id = user_row(db_path, "ivanov")["id"]
        toggle = client.post(f"/admin/users/{student_id}/toggle", data={
            "csrf_token": get_token(client, "/admin/users"),
        })
        check("администратор отключил студента", toggle.status_code == 302)
        check("статус отключения сохранён",
              user_row(db_path, "ivanov")["is_active"] == 0)
        client.post("/logout", data={"csrf_token": get_token(client, "/admin/users")})
        blocked = client.post("/login", data={
            "username": "ivanov", "password": "Student123!",
            "csrf_token": get_token(client, "/login"),
        })
        check("отключённый студент не может войти",
              blocked.status_code == 200
              and "Неверный логин или пароль" in blocked.get_data(as_text=True))

        # 9. Выход закрывает доступ к админ-панели.
        client.post("/login", data={
            "username": "admin", "password": "Admin123!",
            "csrf_token": get_token(client, "/login"),
        })
        client.post("/logout", data={"csrf_token": get_token(client, "/admin/users")})
        after_logout = client.get("/admin/users")
        check("после выхода админ-панель недоступна",
              after_logout.status_code == 302
              and after_logout.headers["Location"].endswith("/login"),
              after_logout.headers.get("Location", ""))

    failed = [r for r in RESULTS if not r[1]]
    print(f"\nИТОГ: {len(RESULTS) - len(failed)}/{len(RESULTS)} прошло, "
          f"{len(failed)} провалено")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
