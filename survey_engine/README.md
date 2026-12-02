# survey_engine — Движок опроса и Сборщик результатов (Этап 1)

Два модуля Этапа 1:

1. **Движок опроса** — последовательный показ вопросов, приём и валидация
   ответов, группировка по спектрам и методикам.
2. **Сборщик результатов** — приём результатов от блоков, выбор лучшей
   реализации из пары команд, сводный «Портрет личности».

Ни один из модулей не содержит логики конкретных спектров: движок работает с
универсальным потоком вопросов и ответов, сборщик — с универсальной структурой
результатов.

## Состав

| Файл | Назначение |
|---|---|
| `contracts.py` | Данные и перечисления: `Question`, `Answer`, `ScaleResult`, `MethodologyResult`, `SpectrumResult`, `Respondent`, `SurveySession`, `AnswerType`, `QuestionDirection`, `NavigationAction`, `SurveyException`, `SpectrumDeclaration`, `SelectionCriteria`, `PersonalityPortrait`, `SpectrumReport` |
| `interfaces.py` | Контракты `IThematicBlock`, `IResultsCollector`, `IUIHandler` |
| `engine.py` | `SurveyEngine` — движок прохождения |
| `collector.py` | Сборщик результатов: `ResultsCollector`, `SimpleResultsCollector` |
| `console_ui.py` | `ConsoleUIHandler` (консольный UI, включая экран «Портрета личности») |
| `selftest.py` | Проверка инвариантов движка: `python -m survey_engine.selftest` |
| `collector_selftest.py` | Проверка сборщика результатов: `python -m survey_engine.collector_selftest` |

Модули Этапа 2 (20 методик / 9 спектров) — в `methodology_blocks/`:

| Файл | Назначение |
|---|---|
| `factory.py` | Сборка блоков: официальные наименования методик, спектры, тип подсчёта |
| `instructions.py` | Тексты инструкций методик: 18 из источников + 2 авторские (M4, M7 — `AUTHORED_INSTRUCTIONS`) |
| `items.py`, `items_docx.py`, `items_manual.py` | Тексты вопросов и утверждений |
| `scales.py` | Авторитетный источник шкал, обратных пунктов и ключей |
| `source_keys.py` | Независимая копия ключей, переписанная из `Методика/`; используется только для сверки в тестах |
| `spec.py` | Спецификации методик и вариантов ответа |
| `blocks.py` | Реализация `IThematicBlock` для методик |
| `methodology_selftest.py` | Проверки ключей, сверка с источниками, разворот и производные шкалы, инструкции и анонимность текстов, варианты вывода: `python -m survey_engine.methodology_blocks.methodology_selftest` |
| `methodology_scenarios_selftest.py` | Тестовые сценарии по каждой методике: `python -m survey_engine.methodology_blocks.methodology_scenarios_selftest` |
| `methodology_docs.py` | Генератор документации по методикам: `python -m survey_engine.methodology_blocks.methodology_docs` |

## Поведение прохождения

1. Вопросы идут строго последовательно в порядке, заданном
   `set_spectrum_order`, без перескакивания.
2. Переход к следующему вопросу открывается **только после принятого ответа**:
   сначала ввод ответа, затем команда навигации. Пока не введён один из
   допустимых вариантов, вопрос задаётся снова. Пустой ввод не считается
   выбором и не продвигает опрос. Приглашение `> ` печатается при **каждой**
   попытке ввода, поэтому после ошибки видно, что программа ждёт ответа.
3. Принимаются и знаки, и слова из списка вариантов: в M1 «да (+)» можно
   ввести как `+`, так и `да`; в M9 «верно (+)» — как `+` или `верно».
   В базу всегда пишется канонический ключ, по которому считаются баллы.
4. Интерфейсного пропуска вопроса нет: «продолжить» доступно только после
   ответа. Поле `Answer.is_skipped` остаётся для данных, где ответ
   отсутствует (импорт/передача неполного результата); такие пункты не дают
   баллов, а методика помечается неполной («пропущено вопросов: N»).
5. `PREVIOUS` («назад») работает без ограничения глубины: каждое нажатие
   возвращает ровно на один вопрос, повторять можно сколько угодно — в том
   числе через границу методики и спектра. Ответ по возвращённому вопросу
   снимается и запрашивается заново; после нового ответа снова открывается
   переход. Единственная граница — первый вопрос опроса: предыдущего у него
   нет, движок сообщает об этом и остаётся на месте.
6. `QUIT` завершает опрос как `interrupted`; уже введённые ответы сохраняются.
7. Сбой одной методики или блока не отменяет результаты остальных: ответы
   сохраняются, проблема фиксируется в `MethodologyResult.error_message`
   и флаге `block_failed`, а статус сессии становится `error`. Опрос при этом
   **доходит до конца**: «error» не прерывает прохождение, прерывает только
   `interrupted` (выход по команде `q`).

Статусы сессии: `completed`, `interrupted`, `error`.

Перед опросом `main.py` проверяет ключи (`validate_keys`): ключ для
несуществующего пункта, ключ для чужой шкалы, ключ вне допустимых вариантов
ответа или отсутствие ключа у пункта match-шкалы печатаются как
`[ВНИМАНИЕ]`; опрос при этом не блокируется.

## Интеграция блока (для команд Этапа 2)

Реализуйте `IThematicBlock` (`survey_engine/interfaces.py`):

| Метод | Смысл |
|---|---|
| `get_spectrum_id()` / `get_spectrum_name()` | Идентификация спектра (уникальный id) |
| `get_instruction(methodology_id)` | Текст инструкции методики (необязательный; пусто — общая инструкция спектра) |
| `get_methodology_name(methodology_id)` | Официальное наименование методики для отчёта (необязательный; пусто — «Методика N») |
| `normalize_answer(methodology_id, question_id, answer)` | Приводит ответ к каноническому виду (регистр); нужен, если интерфейс приводит ввод к нижнему регистру, а ключи записаны заглавными буквами |
| `get_answer_keys(methodology_id, question_id)` | Канонические ключи вариантов ответа вопроса (пусто — свободный текст) |
| `get_methodology_ids()` | Идентификаторы методик спектра в нужном порядке |
| `get_questions(methodology_id)` | Полный список вопросов методики |
| `get_question(methodology_id, local_index)` | Вопрос по 1-based индексу |
| `get_question_count(methodology_id)` | Число вопросов методики |
| `calculate_scores(methodology_id, answers)` | Баллы по шкалам из ответов |
| `interpret_scale(methodology_id, scale_id, raw)` | Текстовая интерпретация шкалы |
| `validate_answer(methodology_id, question_id, answer)` | Допустим ли сырой ответ |
| `get_answer_format_hint(methodology_id, question_id)` | Подсказка формата ввода |
| `get_last_error()` / `clear_error()` | Сообщение ошибки блока движку |

`Question.scoring_map` содержит соответствие «сырой ответ → балл»;
`Question.direction = QuestionDirection.REVERSE` для обратного ключа
(движок развернёт баллы автоматически).

## Сборщик результатов

Второй модуль Этапа 1. Принимает результаты от тематических блоков и
формирует сводный «Портрет личности».

Каждый спектр может быть прислан двумя командами — сборщик принимает обе
реализации и выбирает лучшую. Поэтому приём идёт с указанием `team_id`
(движок передаёт свой в конструкторе):

```python
from survey_engine import (
    SurveyEngine, SimpleResultsCollector, Respondent, SelectionCriteria,
    create_all_blocks
)

collector = SimpleResultsCollector("results.xlsx",
                                   criteria=SelectionCriteria())
engine = SurveyEngine(console_ui, collector, team_id="Команда 1")

# Тексты вопросов попадут в лист «Ответы»
blocks = create_all_blocks()
collector.set_questions(blocks)
for block in blocks:
    engine.register_block(block)

# Декларация: какие спектры обязаны прислать результат. Без неё сборщик
# не отличит «спектр молчит» от «спектр обязан был прислать и не прислал».
for sid in range(1, 10):
    collector.declare_spectrum(SpectrumDeclaration(
        spectrum_id=sid, methodology_ids=[...], team_id="Команда 1"))

session = engine.run_survey(Respondent(name="..."))  # ID генерируется автоматически

portrait = collector.build_portrait(session)
collector.export_portrait(portrait, "portrait.xlsx")
```

### Критерии выбора лучшей реализации из пары

`SelectionCriteria` (`correctness → completeness → speed`, веса 1.0 / 0.6 /
0.4):

1. **Корректность** — доля завершённых методик без сбоев блока; нарушение
   формата обнуляет показатель (такая реализация не допускается к выбору);
2. **Полнота** — доля отвеченных вопросов (знаменатель единый для всех
   команд, иначе сравнение бессмысленно);
3. **Скорость** — относительная: кто прислал первым, тот и лучший.

Выбор детерминирован и объясним в отчёте (`SpectrumReport.notes`).

### Что проверяет сборщик

- все задекларированные спектры в портрете ровно один раз;
- дубликаты (методик, ответов, шкал) внутри результата;
- результат в неверном формате (не `SpectrumResult` / `MethodologyResult` /
  `Answer`, чужой тип `score`);
- нехватку методик относительно декларации;
- незаявленные спектры (прислали, но не декларировали);
- целостность сумм: каждый `ScaleResult.raw_score` считается блоком по ключу.

Проблемы попадают в `PersonalityPortrait.problems` / `SpectrumReport.problems`
и на экран. Портрет `is_complete` только если все спектры закрыты и проблем нет.

## Сквозной запуск

```bash
python -m survey_engine.selftest            # 88 проверок движка
python -m survey_engine.collector_selftest  # 61 проверка сборщика
python main.py                              # полный прогон с портретом
```

По завершении `main.py` печатает «Результаты опроса», затем «Портрет
личности» и сохраняет `results.xlsx` + `portrait.xlsx`. В `results.xlsx`
листы «Сессия», «Методики», «Ответы», «Шкалы»; в листе «Ответы» рядом с
каждым ответом — текст вопроса, тип ответа, варианты и балл. Чтобы тексты
попали в выгрузку, вызовите `collector.set_questions(blocks)` перед опросом.
В `portrait.xlsx` — «Портрет», «Спектры», «Методики», «Шкалы», «Замечания».

Движок показывает инструкцию перед первым вопросом каждой методики (20 раз
за полный опрос). В текстах инструкций нет номеров и названий методик.

## Использование

```python
from survey_engine import (
    SurveyEngine, ConsoleUIHandler, SimpleResultsCollector,
    Respondent, SpectrumDeclaration
)
from survey_engine.methodology_blocks import create_spectrum_block

ui = ConsoleUIHandler(colored=True)
collector = SimpleResultsCollector("results.xlsx")
engine = SurveyEngine(ui, collector, team_id="Команда 1")

blocks = []
for i in range(1, 10):
    block = create_spectrum_block(i)   # реальный блок спектра
    if block:
        blocks.append(block)
        engine.register_block(block)
        collector.declare_spectrum(
            SpectrumDeclaration(spectrum_id=i,
                                methodology_ids=block.get_methodology_ids(),
                                team_id="Команда 1"))

collector.set_questions(blocks)  # тексты вопросов для листа «Ответы»
engine.set_spectrum_order([1, 2, 3, 4, 5, 6, 7, 8, 9])
session = engine.run_survey(Respondent(name="..."))  # ID генерируется автоматически

portrait = collector.build_portrait(session)
collector.export_portrait(portrait, "portrait.xlsx")
ui.show_portrait(portrait)
```

Результат прохождения: `survey_engine.contracts.SurveySession` —
`spectra_results` (`SpectrumResult.methodologies` → `MethodologyResult.scales`
/ `answers`), `all_answers` — все ответы в порядке позиций, `status`.

Результат сборки: `survey_engine.contracts.PersonalityPortrait` —
`spectra` (по одному `SpectrumReport` на спектр, с выбранной командой,
`methodologies`, `problems`, `notes`), `problems`, `is_complete`.

## Проверка

```bash
python -m survey_engine.selftest            # 88 проверок движка
python -m survey_engine.collector_selftest  # 61 проверка сборщика
python -m survey_engine.methodology_blocks.methodology_selftest        # ключи, инструкции, выводы
python -m survey_engine.methodology_blocks.methodology_scenarios_selftest  # 2830 сценариев
```

## Ограничения

- БД и статистика (SPSS) — за рамками этапов 1–2 ТЗ.
- Методика 15 (КМ): ответ — текст. `Answer.score` равен 0, пока психолог
  не разметит обоснования по ключу (максимум 46 баллов: 1 балл за ответ,
  2 — за обоснование); сырые ответы сохраняются полностью, поэтому пересчёт
  возможен без повторного опроса. Пересчёт баллов согласуется
  с заказчиком отдельно (ТЗ, пункт 2).
- Методики 4 и 7: текстовой инструкции в источнике нет — инструкции написаны
  нашей командой (только формат ответа), помечены в `AUTHORED_INSTRUCTIONS`.
- Критерии выбора лучшей реализации из пары согласованы с основным
  разработчиком сборщика; веса можно менять в `SelectionCriteria`, но
  порядок приоритетов (корректность → полнота → скорость) зафиксирован.
