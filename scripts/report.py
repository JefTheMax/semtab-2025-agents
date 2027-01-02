"""Сборка отчёта по зафиксированному эксперименту из опубликованных метрик."""

import csv
import json
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

d = Document()
s = d.sections[0]
s.page_height = Cm(29.7)
s.page_width = Cm(21)
s.left_margin = Cm(2.5)
s.right_margin = Cm(2)
s.top_margin = Cm(2)
s.bottom_margin = Cm(2)
normal = d.styles["Normal"]
normal.font.name = "Times New Roman"
normal.font.size = Pt(12)
normal.font.color.rgb = RGBColor(0, 0, 0)
normal.paragraph_format.space_after = Pt(7)
normal.paragraph_format.line_spacing = 1.13


def line(t, size=12, bold=False, center=False):
    p = d.add_paragraph()
    p.alignment = 1 if center else (0 if bold or "\n" in t else 3)
    r = p.add_run(t)
    r.bold = bold
    r.font.size = Pt(size)
    return p


def heading(t, level=1):
    p = d.add_heading(t, level)
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(8)
    r = p.runs[0]
    r.font.name = "Times New Roman"
    r.font.size = Pt(17 if level == 1 else 14)
    r.font.color.rgb = RGBColor(0, 0, 0)


def grid(rows, widths):
    t = d.add_table(rows=0, cols=len(widths))
    t.autofit = False
    for col, width in zip(t.columns, widths):
        col.width = Cm(width)
    borders = OxmlElement("w:tblBorders")
    for v in ["top", "left", "bottom", "right", "insideH", "insideV"]:
        b = OxmlElement("w:" + v)
        for a, x in [("val", "single"), ("sz", "5"), ("color", "000000")]:
            b.set(qn("w:" + a), x)
        borders.append(b)
    t._tbl.tblPr.append(borders)
    for i, row in enumerate(rows):
        cells = t.add_row().cells
        for j, value in enumerate(row):
            cells[j].width = Cm(widths[j])
            p = cells[j].paragraphs[0]
            p.alignment = 0 if j == 0 else 1
            p.paragraph_format.space_before = Pt(4)
            p.paragraph_format.space_after = Pt(4)
            r = p.add_run(str(value))
            r.font.size = Pt(11)
            r.bold = not i
    d.add_paragraph().paragraph_format.space_after = Pt(0)


foot = s.footer.paragraphs[0]
foot.alignment = WD_ALIGN_PARAGRAPH.CENTER
field = OxmlElement("w:fldSimple")
field.set(qn("w:instr"), "PAGE")
foot._p.append(field)


def load(p):
    return json.loads((Path("results") / p).read_text("utf8"))


def num(n):
    return f"{n:,}".replace(",", " ")


def fmt(v, k=4):
    return f"{v:.{k}f}".replace(".", ",")


def page(title):
    d.add_page_break()
    heading(title)


from scripts.evaluate import evaluate
from scripts.figures import DIR, flow, scores
from src.tools.sparql import CWE, LocalGraph

metrics = load("metrics.json")
exp = load("experiments.json")
wiki = load("history/summary.json")
data = load("analysis.json")
mam = data["mammotab"]
test = data["secu_test"]
usage = load("usage.json")
sample = load("sampling.json")
splits = load("splits.json")
tax = load("taxonomy.json")
audit = load("audit.json")
diag = load("diagnostics.json")
prior_run = load("archive/a816e15/metrics.json")
controls = load("secu_table/preprocessing.json")
extras = load("secu_test/preprocessing.json")
cases = [
    ("MammoTab CEA", "mammotab_cea"),
    ("Secu CEA", "secu_table_cea"),
    ("Secu CTA", "secu_table_cta"),
    ("Secu CPA", "secu_table_cpa"),
]
w = metrics["mammotab_cea"]


def pct(x):
    return fmt(100 * x, 2) + " %"


def delta(x):
    return ("+" if x > 0 else "") + fmt(x)


def pic(name):
    p = d.add_paragraph()
    p.alignment = 1
    p.add_run().add_picture(str(DIR / name), width=Cm(16.3))


def trace(track):
    with (Path("results") / track / "reviews.jsonl").open(encoding="utf8") as f:
        yield from map(json.loads, f)


flow()
primary_scores = load("final.json")
fullsample = primary_scores["mammotab_complete"]
fullcost = load("complete/usage.json")
selection = load("complete/selection.json")
details = load("secu_wiki/audit.json")
context_audit = load("context_audit.json")
wm = context_audit["secu_wiki"]
mm = context_audit["complete"]
scores({**metrics, "mammotab_cea": fullsample["after"]}, cases)
line("Системы искусственного интеллекта", 13, True, True)
line("Отчёт по семестровой работе", 14, True, True)
line("Разработка LLM-агентов для семантической интерпретации таблиц", 18, True, True)
heading("1. Постановка задачи и данные")
line(
    "Цель работы заключается в автоматической привязке элементов таблицы к графу знаний. В MammoTab заголовки обезличены. В Secu-Table встречаются пропуски и опечатки. Агентам нужно найти сущность для ячейки (CEA), определить класс столбца (CTA) и свойство, которое связывает два столбца (CPA)."
)
grid(
    [
        ["Набор", "Таблиц", "Проверка результата"],
        ["MammoTab", "500", "CEA с QID или NIL"],
        ["Secu-Table, эталон", "76", "CEA, CTA и CPA по SEPSES"],
        ["Secu-Table, тест", num(test["tables"]), "Охват без эталонных ответов"],
    ],
    [6, 2.5, 7.9],
)
heading("Основная выборка MammoTab", 2)
line(
    f"Из {num(sample['corpus']['count'])} таблиц корпуса {num(selection['eligible'])} имеют известные ответы на всех целевых позициях. После исключения отдельной серии из 20 таблиц из каждой десятой части по размеру случайно выбраны 50 файлов. Всего {num(fullsample['after']['targets'])} целей без UNKNOWN. Отбор учитывал только наличие разметки и размер файла. Результаты приведены в разделах 7, 17 и 18."
)
heading("Предыдущая выборка для сравнения", 2)
line(
    "Для сопоставления сохранена случайная выборка без фильтра полноты. Из 50 файлов каждой группы 32 отведены для разработки и 18 для контроля. Начальное значение генератора в обеих сериях равно 20250720."
)
g = sample["corpus_gt"]
grid(
    [
        ["Показатель", "Корпус", "Прежняя выборка"],
        [
            "Медиана размера CSV, байт",
            fmt(sample["corpus"]["median"], 0),
            fmt(sample["sample"]["median"], 0),
        ],
        [
            "Средний размер, байт",
            fmt(sample["corpus"]["mean"], 2),
            fmt(sample["sample"]["mean"], 2),
        ],
        [
            "Доля NIL среди известных меток",
            pct(g["NIL"] / (g["NIL"] + g["QID"])),
            pct(sample["sample_gt"]["NIL"] / w["targets"]),
        ],
    ],
    [8.4, 4, 4],
)
line(
    f"В 500 таблицах обработана {num(w['predictions'])} целевая позиция. Соседние ячейки использованы как контекст. Разделы 4–6 и 8–15 описывают прежние опыты MammoTab и проверки SEPSES. Оценки двух выборок не объединяются.",
    11,
)

page("2. Архитектура агентной системы")
line(
    "В основной выборке MammoTab и в Secu-Table Wikidata обе роли выполняет локальная Qwen2.5-1.5B-Instruct. Для SEPSES и прежних опытов использована Qwen2.5-7B-Instruct. Квантизация обеих моделей Q4_K_M. Сервер llama.cpp принимает запросы на 127.0.0.1:18091. Оркестратор написан на Python. Отдельные системные инструкции задают обязанности аннотатора и проверяющего."
)
pic("flow.png")
line(
    "Рисунок 1 – Обмен данными между агентами, инструментами и оценщиком",
    10,
    False,
    True,
)
heading("Цикл действий", 2)
line(
    "Аннотатор получает примеры соседних ячеек, запрашивает инструмент и по его ответу принимает решение или вызывает второй инструмент. Модель выбирает разрешённое действие по букве. Программа извлекает идентификатор из локального индекса. Модель не генерирует QID."
)
grid(
    [
        ["Команда", "Доступные сведения"],
        ["L · поиск", "Метки, синонимы, названия классов и свойств"],
        ["S · SPARQL", "Тип объекта, связи, диапазон и область определения"],
        ["P · свойства", "Значения и признаки, извлечённые по URI объекта"],
    ],
    [4.6, 11.8],
)
line(
    "Проверяющий получает заново сформированные альтернативы и может отказаться от ссылки. Система сохраняет команды, наблюдения, решения и координаты. Совпадающие запросы к одной роли с одинаковой конфигурацией исполняются один раз за прогон."
)

page("3. Графы знаний и границы покрытия")
heading("Историческая Wikidata", 2)
line(
    "Кандидаты найдены по тексту ячеек, названиям статей, вариантам написания и связанным объектам. При подготовке графа использован поиск по современным названиям. Для каждого кандидата получена последняя доступная редакция на 20.07.2024 до 23:59:59 UTC включительно. В граф включены только доступные записи с названием. Все факты взяты из соответствующей редакции."
)
basecount = load("archive/b339ecf/summary.json")["requested"]
grid(
    [
        ["Проверка", "Результат"],
        [
            "Проверено кандидатов / из них новых",
            num(wiki["requested"]) + " / " + num(wiki["requested"] - basecount),
        ],
        [
            "Включено сущностей / RDF-троек",
            num(wiki["entities"]) + " / " + num(wiki["triples"]),
        ],
        ["Исключено из поиска служебных записей", num(wiki["disambiguation"])],
        [
            "Последняя редакция в графе",
            wiki["latest"].replace("T", " ").replace("Z", " UTC"),
        ],
        [
            "Доступность требуемых QID по ячейкам",
            pct(mam["eligible_qid_targets"] / mam["qid_targets"]),
        ],
    ],
    [9.8, 6.6],
)
line(
    "Все включённые редакции обработаны по одному списку из 25 свойств. К английским именам добавлены исторические метки ещё шести языков. Контроль включает хеш снимка, сверку истории и всех троек. Полный дамп не скачивался. Ограниченный состав индекса влияет на число ответов NIL."
)
heading("Предметный граф SEPSES CSKG", 2)
line(
    f"В PyOxigraph загружены две версии схемы CWE, схема CVE и проекция каталога CWE {tax['version']}. Правила SEPSES применены в части идентификаторов, классов, библиографических ссылок и отношений. Основной граф содержит {num(tax['triples'])} троек и {num(tax['references'])} библиографических записей. Индекс CVE содержит {num(tax['registry'])} кодов с типом, меткой, идентификатором и принадлежностью к каталогу."
)
line(
    f"Число связей CVE с CWE составило {num(next(v for k, v in tax['counts'].items() if k.endswith('hasCWE')))}. Число путей до смежных категорий составило {num(tax['paths'])}. Для пяти типов связей проверены типы объектов. Каталог CWE {tax['legacy']['version']} дал {tax['legacy']['renamed']} прежних названий. Ссылки CVE указывают на записи CWE, где упомянут код. Обе проекции ограничены выбранными полями. Версии источников зафиксированы в config/sources.json."
)

page("4. Очистка и использование контекста")
heading("Обработка Secu-Table", 2)
line(
    "Нормализация Unicode и пробелов, удаление HTML и очистка числовых ключей сохраняют расположение строк. Следующий этап распознаёт перестановку слов по уникальному набору терминов. Для приближённого исправления названия требуется сходство от 96 баллов и отрыв минимум на четыре балла. Для категорий используются ограниченные словари."
)
grid(
    [["Вид исправления", "76 таблиц", "1 478 таблиц"]]
    + [
        [name, num(controls.get(k, 0)), num(extras.get(k, 0))]
        for k, name in [
            ("spelling", "Правописание названий"),
            ("word_order_or_case", "Порядок слов или регистр"),
            ("identifier", "Разделители кодов CVE"),
            ("category", "Категории"),
            ("noise", "Шум в текстовых полях"),
        ]
    ],
    [8.5, 3.9, 4],
)
line(
    "В таблице приведены операции после базовой очистки. Локальный журнал хранит исходные и итоговые значения по координатам. Исправленный код должен присутствовать в реестре. Недостающие цифры не достраиваются. Для выбора класса и отношения сопоставляются заголовок, профиль значений, тип субъекта, факты и ограничения схемы."
)
heading("Обработка MammoTab без заголовков", 2)
line(
    "Для отдельного текстового столбца аннотатор видит до трёх примеров из разных участков таблицы вместе с соседними значениями. Он выбирает смысловую категорию столбца. Чисто числовые значения не требуют отдельной классификации тематики. Затем по точным совпадениям рассчитывается профиль столбца по классу, занятию и виду спорта."
)
line(
    "Для каждой целевой ячейки учитываются соседние значения строки, даты, пересечение слов с описанием и связанные сущности. Для текстовых пропусков от трёх символов, неоднозначностей и слабых совпадений по псевдониму выполняется повторный поиск. Проверяющий видит до двух кандидатов с описаниями и вариант NIL."
)
types = audit["mammotab"]["types"]
line("По журналу аннотатора получены следующие количества гипотез для столбцов.", 11)
grid(
    [
        ["Люди", "География", "Команды", "Прочие"],
        [num(types.get(k, 0)) for k in ["P", "G", "S", "O"]],
    ],
    [4.1] * 4,
)

page("5. Самокоррекция и порядок вариантов")
line(
    "Для каждого случая с кандидатами порядок альтернатив определяется воспроизводимой жеребьёвкой. После первого выбора проверяющему предъявляются те же факты с циклически сдвинутыми вариантами. Предыдущий ответ ему не передаётся. Сравнение выполняется по смыслу ответов после обратного преобразования букв."
)
line(
    "При расхождении система повторяет проверку по графу. Предложение сохраняется, если данных для замены мало. В MammoTab возможен выбор единственного кандидата с подходящим типом и близким названием. В Secu-Table проверяются сходство названия, описание и метаданные. При конфликте ключей сравниваются названия, описания и метаданные обоих кандидатов. В MammoTab при споре учитывается разрыв рейтинга от 8 баллов при наличии двух кандидатов."
)
qa = [audit["mammotab"]["cea"]] + [
    audit["secu_table"][t] for t in ("cea", "cta", "cpa")
]
grid(
    [["Задача", "Проверок", "Пар запросов¹", "Согласие", "Вне 1-й позиции²"]]
    + [
        [
            label,
            num(a["verified"]),
            num(a["unique_questions"]),
            pct(a["stable"] / a["verified"]),
            num(a["other_position"]),
        ]
        for (label, key), a in zip(cases, qa)
    ],
    [4.2, 2.65, 3.1, 2.9, 3.55],
)
line(
    "¹ Различные пары запросов с учётом кэша. ² Число решений, где при первом предъявлении выбран любой вариант, кроме первого, включая отказ. Единица подсчёта в остальных столбцах – координата.",
    10,
)
line(
    f"Число проверок MammoTab с устойчивым выбором второго кандидата составило {num(qa[0]['stable_alternative'])}. Отказ при обоих предъявлениях зарегистрирован {num(qa[0]['stable_abstain'])} раз. При несовпадении ответов нельзя уверенно отделить предпочтение позиции от влияния текста. Согласие также не доказывает правильность."
)
a = qa[1]
line(
    f"Для CEA Secu-Table использовано {num(a['adjudication'])} дополнительных проверок, из них положительных {num(a['confirmed'])}. Для принятия ссылки нужны согласие модели, тип в графе и независимые признаки строки. Всего принято ссылок по итогам этих проверок – {diag['secu_table']['evidence'].get('accepted', 0)}, из них верны {diag['secu_table']['evidence'].get('correct', 0)}. Повторное использование запросов ограничивает независимость наблюдений."
)
heading("Как проверить выбор", 2)
line(
    "Идентификаторы шагов из reviews.jsonl ссылаются на записи calls.json. Поля order и votes хранят порядок и расшифрованные ответы. Поле repeat указывает второй запрос, before и after содержат исходный и итоговый идентификаторы.",
    11,
)

page("6. Восстановление решений по журналу")
heading("Пример CPA для table1.csv", 2)
calls = load("secu_table/calls.json")
rec = next(
    (
        r
        for r in trace("secu_table")
        if r["task"] == "cpa"
        and r["table"] == "table1"
        and r["coords"] == [0, 2]
        and r["verified"]
    ),
    None,
)
if rec:
    line(
        "Столбец 0 содержит код CWE, столбец 2 называется Weakness Abstraction. При расширенном поиске учитываются названия, факты, область определения и диапазон свойства."
    )
    steps = [calls[k] for k in rec["steps"] + [rec["repeat"]]]
    grid(
        [
            ["Этап", "Наблюдение и действие"],
            ["Начальный ответ", rec["before"].split("#")[-1] or "пропуск"],
            [
                "Инструменты",
                ", ".join(
                    v["action"] for v in steps[:-2] if v["action"] in ("L", "P", "S")
                ),
            ],
            [
                "Первый ответ",
                steps[-2]["message"].splitlines()[-1] + " → " + steps[-2]["action"],
            ],
            [
                "Перестановка",
                steps[-1]["message"].splitlines()[-1] + " → " + steps[-1]["action"],
            ],
            ["Итог", rec["after"].split("#")[-1] or "пропуск"],
        ],
        [4.5, 11.9],
    )
    line("Контрольный запрос для первой строки проверяет наличие значения в графе.")
    line(
        "PREFIX cwe: <http://w3id.org/sepses/vocab/ref/cwe#>\nSELECT ?v WHERE {\n  <http://w3id.org/sepses/resource/cwe/CWE-20> cwe:abstraction ?v .\n}",
        11,
    )
    v = next(
        LocalGraph("graphs/sepses").query(
            f"<http://w3id.org/sepses/resource/cwe/CWE-20> <{CWE}abstraction> ?v"
        ),
        None,
    )
    if v:
        line(
            f"В графе найдено значение «{v['v']}». В столбце представлены уровни абстракции."
        )
heading("Пример CEA без информативного заголовка", 2)
from scripts.diagnostics import answers as exported

answers = dict(exported("mammotab", "cea"))
blind = dict(exported("mammotab", "cea", "blind"))
gold = {
    (n, i, j): q
    for n, i, j, q in json.load(open("data/ground_truth/mammotab/cea.json"))
}


def raw(key):
    n, i, j = key
    return json.loads(Path("data/prepared/population", n + ".json").read_text("utf8"))[
        "rows"
    ][i][j]


def tidy(v):
    return " ".join(v.split()).replace(chr(8212), chr(8211))


def coord(key):
    return f"{key[0]}.csv, строка {key[1]}, столбец {key[2]}"


def positive():
    for r in trace("mammotab"):
        k = r["table"], *r["coords"]
        if (
            r.get("stable")
            and r["neighbors"]
            and gold.get(k) == r["after"] != "NIL"
            and len(r["alternatives"]) == 2
            and blind[k] != r["after"]
            and len(raw(k)) <= 35
        ):
            yield k, r


item = next(positive(), None)
if item:
    k, r = item
    line(
        f"В {coord(k)} записано «{tidy(raw(k))}». Рядом находятся «{tidy(r['neighbors'])[:65]}». Варианты {r['alternatives'][0][0]} и {r['alternatives'][1][0]} набрали {fmt(r['alternatives'][0][2], 1)} и {fmt(r['alternatives'][1][2], 1)} балла. Без контекста получен ответ {blind[k]}. С соседями оба предъявления дали {r['after']}, что совпало с эталоном."
    )
else:
    line("Подходящего примера устойчивого улучшения в этой серии не найдено.")
line(
    "Для CWE метка платформы в RDF составлена из названия записи и кода. Для CVE меткой служит код. В CEA записаны индексы строки и столбца с нуля, в CTA – номер столбца с нуля, в CPA – столбец 0 и цель от 1. Для SEPSES сохранены полные URI.",
    11,
)

page("7. Основная выборка и результаты SEPSES")
line(
    "По правилам SemTab-2025 точность P = C / A, полнота R = C / G, F1 = 2PR / (P + R). Здесь C обозначает число совпадений, A – поданные ответы на оцениваемые позиции, G – число уникальных целей с известным ответом. При нулевом знаменателе скрипт возвращает ноль. Основная метрика ранжирования – F1."
)
grid(
    [["Задача", "C / A / G", "P", "R", "F1"]]
    + [
        [
            label,
            " / ".join(num(r[k]) for k in ["correct", "submitted", "targets"]),
            fmt(r["precision"]),
            fmt(r["recall"]),
            fmt(r["f1"]),
        ]
        for label, key in cases
        for r in [fullsample["after"] if key == "mammotab_cea" else metrics[key]]
    ],
    [3.9, 5.9, 2.2, 2.2, 2.2],
)
pic("metrics.png")
line("Рисунок 2 – Качество итогового аннотирования на известных целях", 10, False, True)
line(
    f"Для основной выборки в data/targets/complete.json сохранены координаты без ответов. Среди целей {num(fullsample['qid'])} QID и {num(fullsample['nil'])} NIL. На позиции NIL верен только отказ. Эталонные идентификаторы читает скрипт оценки после записи обеих выгрузок."
)
line(
    "Для SEPSES цели CEA есть в 76 таблицах, CTA в 75, CPA в 74. Одинаковые строки эталонов объединены по координате. Повторные предсказания запрещены. При строгом сравнении URI недостающий ответ снижает полноту. Использован локальный оценщик. Официальный сервер соревнования не применялся."
)

page("8. Прежняя выборка и сравнение с правилами")
line(
    "Для сравнения сохранены предложения до проверки, итоговые решения и независимый расчёт программного ранжирования. В режиме без модели алгоритм выбирает первый допустимый вариант расширенного поиска. Условия сравниваются на одних и тех же таблицах."
)
grid(
    [["Задача", "Без LLM", "До проверки", "После", "Исправлено / потеряно"]]
    + [
        [
            label,
            fmt(e["controls"]["rules"]["f1"]),
            fmt(e["before"]["f1"]),
            fmt(e["after"]["f1"]),
            f"{num(e['fixed'])} / {num(e['regressed'])}",
        ]
        for label, k in cases
        for e in [exp[k]]
    ],
    [3.9, 2.5, 3.2, 2.6, 4.2],
)
line(
    "Исправление означает переход к верному ответу. Потерей считается переход от правильного ответа к ошибке. Разность между первичным и итоговым результатами учитывает одновременно расширение поиска, проверку свойств и действия второй роли."
)
heading("Влияние соседних ячеек", 2)
grid(
    [["MammoTab", "Целей", "Без контекста", "С контекстом", "Изменение F1"]]
    + [
        [
            label,
            num(e["after"]["targets"]),
            fmt(e["controls"]["blind"]["f1"]),
            fmt(e["after"]["f1"]),
            delta(e["after"]["f1"] - e["controls"]["blind"]["f1"]),
        ]
        for label, k in [
            ("Основная", "development"),
            ("Контроль", "holdout"),
            ("Все таблицы", "mammotab_cea"),
        ]
        for e in [exp[k]]
    ],
    [3.5, 2.3, 3.65, 3.6, 3.35],
)
line(
    f"Без контекста отключены классификация столбца и признаки соседей. У основной части из 320 таблиц доля NIL равна {pct(splits['development']['nil'] / splits['development']['known'])}, у контрольной из 180 таблиц она равна {pct(splits['holdout']['nil'] / splits['holdout']['known'])}. Для построения графа использованы открытые тексты обеих частей. Результаты относятся к этому корпусу."
)
heading("Влияние предобработки Secu-Table", 2)
grid(
    [["Задача", "Без очистки", "С очисткой", "Изменение F1"]]
    + [
        [
            label,
            fmt(e["controls"]["uncleaned"]["f1"]),
            fmt(e["after"]["f1"]),
            delta(e["after"]["f1"] - e["controls"]["uncleaned"]["f1"]),
        ]
        for label, k in cases[1:]
        for e in [exp[k]]
    ],
    [4.1, 4, 4, 4.3],
)
line(
    "Контрольный запуск использовал исходные поля CSV. Нормализация внутри поиска сохранялась. Изменение качества зависит от задачи. Например, замена близких терминов способна удалить различия между записями.",
    11,
)

page("9. Ошибки прежней выборки и SEPSES")
err = mam["errors"]
line(
    f"В MammoTab обнаружено {num(err.get('false_nil', 0))} пропущенных ссылок, {num(err.get('wrong_entity', 0))} ошибок выбора объекта и {num(err.get('false_link', 0))} ссылок вместо NIL. Среди пропущенных ссылок в {num(mam['false_nil_detail'].get('outside_index', 0))} случаях нужного кандидата не было в поисковом индексе."
)
with open("results/history/revisions.csv", encoding="utf8") as f:
    good = {
        r["qid"]
        for r in csv.DictReader(f)
        if r["status"] == "ok" and r["disambiguation"] == "0"
    }
k = next(
    (
        k
        for k, q in gold.items()
        if q != "NIL"
        and q not in good
        and answers[k] == "NIL"
        and 5 < len(raw(k)) < 35
        and raw(k).replace(" ", "").isalpha()
    ),
    None,
)
if k:
    heading("Случай 1. Недоступная сущность", 2)
    line(
        f"В {coord(k)} записано «{tidy(raw(k))}». Эталон указывает {gold[k]}, система вернула NIL. Объекта нет в поисковом индексе. Перестановка вариантов не поможет. Требуется расширить поиск по альтернативным именам и связанным статьям до формирования локального снимка."
    )
k = next(
    (
        k
        for k, q in gold.items()
        if q == "NIL"
        and answers[k] != "NIL"
        and 3 < len(raw(k)) < 32
        and raw(k).replace(" ", "").isalpha()
    ),
    None,
)
if k:
    heading("Случай 2. Ложная привязка", 2)
    name = next(
        (
            label
            for t, i, j, q, label in list(
                csv.reader(open("results/mammotab/cea.csv", encoding="utf8"))
            )[1:]
            if (Path(t).stem, int(i), int(j)) == k
        ),
        "",
    )
    reviewed = next(
        (r for r in trace("mammotab") if (r["table"], *r["coords"]) == k), None
    )
    selected = next(
        (v for v in (reviewed or {}).get("alternatives", []) if v[0] == answers[k]),
        None,
    )
    note = (
        f"Сходство названий составило {fmt(selected[1], 1)} балла, итоговая оценка с контекстом – {fmt(selected[2], 1)}. Исходный ответ {reviewed['before']}."
        if selected
        else ""
    )
    import gzip

    record_row = json.loads(
        Path("data/prepared/population", k[0] + ".json").read_text("utf8")
    )["rows"][k[1]]
    adjacent = " | ".join(record_row[: k[2]] + record_row[k[2] + 1 :])[:75]
    with gzip.open(
        "results/history/wikidata-20240720.jsonl.gz", "rt", encoding="utf8"
    ) as stream:
        person = next(x for x in map(json.loads, stream) if x["qid"] == answers[k])
    route = (
        "Проверяющий рассматривал кандидата."
        if reviewed
        else "Повторный выбор не запускался."
    )
    explanation = f"Соседи «{tidy(adjacent)}». В графе указано «{tidy(person['description'])[:60]}». {route} "
    if "Delete" in adjacent and "referee" in person["description"]:
        explanation += "Даты и пометка Delete относятся к записи таблицы. Они не подтверждают профессию судьи. Нужно проверять роль объекта и допускать NIL даже при точном имени."
    line(
        f"В {coord(k)} для «{tidy(raw(k))}» получен {answers[k]} («{tidy(name)[:44]}»). Эталон требует NIL. {note} Совпадения имени недостаточно для подтверждения личности. {explanation}"
    )
_, errors = evaluate("secu_table", "cea")
missing = next(
    (r for r in errors if not r[-1] and r[0] == "table4"),
    next((r for r in errors if not r[-1]), None),
)
if missing:
    heading("Случай 3. Потеря ссылки Secu-Table", 2)
    row = json.loads(
        Path("data/prepared/secu_table", missing[0] + ".json").read_text("utf8")
    )["rows"][missing[1]]
    record = next(
        (
            r
            for r in trace("secu_table")
            if r["table"] == missing[0]
            and r["task"] == "cea"
            and r["coords"] == list(missing[1:3])
        ),
        None,
    )
    reason = (record or {}).get("reason")
    cause = (
        "Поиск не выдал кандидата для проверки."
        if reason is None
        else "Модель нашла кандидата, но независимых подтверждений недостаточно."
        if reason == "weak match without independent evidence"
        else "После проверки система отказалась от ссылки."
    )
    if record and reason == "weak match without independent evidence":
        import re

        hint = re.search(
            r"title similarity (\d+) description (\d+) matching metadata (\d+)",
            record["context"],
        )
        if hint:
            cause += f" Сходство названия – {hint[1]} баллов из 100, описания – {hint[2]}. Совпадений метаданных – {hint[3]}."
    line(
        f"В {coord(missing)} поле ключа {('не заполнено' if not row[0] else 'содержит значение')}. Ожидался объект {missing[-2].split('/')[-1]}. {cause} Стоит проверить альтернативные названия и совпадение с описанием. Восстанавливать номер по соседним строкам ненадёжно."
    )
bad = next((r for r in diag["cta"]["mismatches"] if r["equivalent"]), None)
if bad:
    heading("Случай 4. Версии словаря", 2)
    line(
        f"В {bad['table']}.csv, столбец {bad['column']}, ожидался AplicablePlatform с одной p. Ответ ApplicablePlatform с двумя p присутствует в другой версии схемы. Таких расхождений {audit['mismatches']}. Официальные строки сохранены. Влияние сопоставления написаний измерено отдельно."
    )
line(
    f"CPA имеет {metrics['secu_table_cpa']['correct']} верных ответов. Без эталона остаются {metrics['secu_table_cpa']['unscored']} ответов, исключённых из расчёта.",
    11,
)

page("10. Охват и вычислительные затраты")
line(
    f"Тестовый архив Secu-Table содержит {num(test['tables'])} таблиц и {num(test['rows'])} строк данных. Размеры и имена сверены с архивом. Получено {num(test['cea'])} ссылок, {num(test['cta'])} классов и {num(test['cpa'])} предикатов. Охват строк равен {pct(test['cea'] / test['rows'])}. Без ссылки осталось {num(test['unlinked'])} строк."
)
line(
    "Таблицы без найденных ссылок – "
    + ", ".join(test["no_matches"])
    + ". Для "
    + ", ".join(test["no_pairs"])
    + " нет пары столбцов. Открытая разметка тестовой части отсутствует. Её охват не является оценкой точности."
)
gaps = diag["secu_test"]["no_link_gaps"]
line(
    f"Из всех пропусков в тестовой части {num(diag['secu_test']['gaps'].get('reserved', 0))} относятся к строкам с ключом и пометкой RESERVED в описании. В таблицах без ссылок таких строк {num(gaps.get('reserved', 0))}, ещё в {num(gaps.get('empty_key', 0))} отсутствует ключ. Пометка отражает содержание таблицы на момент её создания.",
    11,
)
cv = load("reconciliation.json")["cve_review"]
line(
    f"В {num(cv['tables'])} таблицах CVE проверяющий выборочно проверил {num(cv.get('exact', 0))} точных ключей и {num(cv.get('no_candidate', 0))} строк без кандидата. Пропуски не заполнялись догадками.",
    10,
)
heading("Стоимость локального эксперимента", 2)
mainkeys = [
    ("MammoTab", "mammotab"),
    ("Secu, эталон", "secu_table"),
    ("Secu, тест", "secu_test"),
]
extra = [("Без соседей", "mammo_blind"), ("Без очистки", "secu_raw")]


def totals(names):
    return {
        k: sum(usage[x][k] for _, x in names)
        for k in ["calls", "input", "output", "tokens", "seconds", "elapsed_seconds"]
    }


full = totals(mainkeys + extra)
primary = totals(mainkeys)
grid(
    [["Прогон", "Вызовы", "Вход", "Выход", "LLM, с", "Этап, с"]]
    + [
        [
            name,
            num(row["calls"]),
            num(row["input"]),
            num(row["output"]),
            fmt(row["seconds"], 1),
            fmt(row["elapsed_seconds"], 1),
        ]
        for name, row in [(n, usage[k]) for n, k in mainkeys]
        + [("Основные", primary)]
        + [(n, usage[k]) for n, k in extra]
        + [("Всего", full)]
    ],
    [3.6, 2.4, 2.9, 2.4, 2.5, 2.6],
)
line(
    f"При повторе прежней выборки и SEPSES по журналам потрачено {num(primary['tokens'])} токенов. Вместе с двумя дополнительными прогонами получено {num(full['tokens'])} токенов за {fmt(full['elapsed_seconds'] / 60, 2)} мин. Платные API не использовались. Повторное использование одинаковых запросов не расходует токены."
)
line(
    (
        f"Число восстановленных запросов MammoTab с учётом затрат составляет {num(usage['mammotab']['restored_calls'])}. "
        if usage["mammotab"].get("restored_calls")
        else ""
    )
    + (
        f"В пяти сериях повторно использовано {num(sum(v['cache_hits'] for v in usage.values()))} локальных ответов. Указана стоимость повторного расчёта с кэшем.  "
        if any(v["cache_hits"] for v in usage.values())
        else ""
    )
    + "Время LLM входит в длительность этапа, которая охватывает чтение графа, обработку строк, обращения к модели и запись результатов. Подготовка данных, запуск сервера, расчёт метрик, программные варианты без LLM и пробные запуски не включены."
)
resources = [
    usage[k]["resources"] for _, k in mainkeys + extra if usage[k].get("resources")
]
if resources:
    line(
        f"По данным мониторинга использовалась {resources[0]['gpu']}. По выборочным замерам каждые пять секунд на всей машине занято до {num(max(r['gpu_used_max_mib'] for r in resources))} МиБ видеопамяти из {num(resources[0]['gpu_total_mib'])} и до {num(max(r['ram_used_max_mib'] for r in resources))} МиБ оперативной памяти. Эти значения включают фоновые процессы.",
        11,
    )

page("11. Прежняя выборка и доступность сущностей")
by = diag["mammotab"]
line(
    "В каждой группе по 50 таблиц. Медианы рассчитаны по исходным размерам таблиц. Столбец «Предел» показывает долю целей, где ответ NIL либо требуемый QID есть в индексе. При выдаче ответа для каждой известной позиции это верхняя граница F1."
)
grid(
    [["Дециль", "Строк", "Столбцов", "Целей", "F1", "Предел"]]
    + [
        [
            i,
            fmt(v["median_rows"], 1),
            fmt(v["median_columns"], 1),
            num(v["targets"]),
            fmt(v["f1"]),
            fmt(v["ceiling"]),
        ]
        for i, v in by["deciles"].items()
    ]
    + [
        [
            "Все",
            fmt(by["all"]["median_rows"], 1),
            fmt(by["all"]["median_columns"], 1),
            num(w["targets"]),
            fmt(w["f1"]),
            fmt(by["all"]["ceiling"]),
        ]
    ],
    [2.2, 2.2, 2.7, 3.1, 3, 3.2],
)
heading("Вклад отдельных таблиц", 2)
line(
    f"При равном весе каждой таблицы средняя доля верных ответов составила {pct(by['all']['macro'])}. Таблица {mam['largest']}.csv содержит {num(mam['largest_nils'])} из {num(sample['sample_gt']['NIL'])} значений NIL. Без неё F1 составляет {fmt(mam['other_tables']['f1'])}. Основная оценка включает все 500 таблиц."
)
line(
    f"В версии b339ecf до расширения индекса были доступны {num(load('archive/b339ecf/analysis.json')['mammotab']['eligible_qid_targets'])} нужных QID по ячейкам. Теперь доступны {num(mam['eligible_qid_targets'])}. При этом изменились и правила выбора, поэтому разность качества не измеряет изолированный эффект графа."
)
line(
    "Группы по размеру уменьшают риск пропустить короткие или длинные таблицы. Распределение тем по всему корпусу неизвестно. Контрольная часть уже участвовала в предыдущем сравнении, её нельзя считать новой независимой выборкой.",
    11,
)

page("12. Проверка согласованности и оценок")
heading("Единицы оценки", 2)
line(
    "Оценка учитывает только позиции с заданным эталоном. Если верны три из четырёх поданных ответов при пяти целях, то P = 0,75, R = 0,60 и F1 = 0,6667. Если эталон равен NIL, правильным считается только NIL."
)
heading("Проверка прежней выборки MammoTab", 2)
line(
    "Файл sample_validation.csv содержит по одной записи для каждой таблицы. В каждой есть от 3 до 1 464 известных ответов. В 494 таблицах встречаются идентификаторы QID, ещё в шести все известные ответы равны NIL. В 405 таблицах часть целей помечена UNKNOWN. В остальных 95 таблицах известны все цели."
)
line(
    "Для оценки из двух наборов предсказаний выбраны одинаковые 13 177 позиций. Они сохранены в evaluated/cea_before.csv и cea_after.csv. Файл changes.csv перечисляет переходы от ошибки к верному ответу и обратно."
)
heading("Проверка схемы Secu-Table", 2)
line(
    f"Диапазон CPA должен соответствовать классу CTA с учётом двух написаний ApplicablePlatform. На тестовых таблицах проверено {num(diag['secu_test']['compatible'].get('typed_pairs', 0))} пар с классом, среди них {num(diag['secu_test']['compatible'].get('reference_pairs', 0))} пар с Reference. Несовместимых пар не обнаружено. Это проверка схемы, она не доказывает истинность каждой ссылки."
)
line(
    f"При учёте только эквивалентности двух написаний класса F1 для CTA равна {fmt(diag['cta']['spelling_only']['f1'])}. Строгий результат {fmt(diag['cta']['strict']['f1'])} оставлен основным. В table14 позиция 10 названа Alternate Terms, а эталон указывает ModeOfIntroduction. Столбец Modes Of Introduction находится на позиции 11. Автоматический сдвиг индексов не применялся."
)
line(
    "В results/diagnostics.json сохранены заголовки, эталоны и ответы. Отдельные coverage.csv показывают пропуски по каждой таблице.",
    11,
)

page("13. Сравнение с предыдущей версией")
line(
    "Оба эксперимента используют одни и те же 500 таблиц MammoTab и 76 размеченных таблиц Secu-Table. Метрики первого запуска сохранены в results/archive/a816e15/metrics.json. Разность выражена в долях единицы."
)
grid(
    [["Задача", "Ранее F1", "Сейчас F1", "Изменение"]]
    + [
        [
            label,
            fmt(prior_run[k]["f1"]),
            fmt(metrics[k]["f1"]),
            delta(metrics[k]["f1"] - prior_run[k]["f1"]),
        ]
        for label, k in cases
    ],
    [4.4, 3.7, 4, 4.3],
)
heading("Как агенты использовали инструменты", 2)
line(
    "Аннотатор видел примеры строк и оценку покрытия ключей. Он выбирал точную привязку E или восстановление пропусков D. Проверяющий запрашивал признаки независимо. В таблице E и D считаются по таблицам, L, S и P – по уникальным запросам к модели, завершившимся выбором инструмента."
)
grid(
    [["Набор", "E", "D", "Поиск L", "SPARQL S", "Свойства P"]]
    + [
        [
            label,
            num(diag[k]["strategies"].get("E", 0)),
            num(diag[k]["strategies"].get("D", 0)),
            *[num(audit[k]["tool_choices"].get(cmd, 0)) for cmd in "LSP"],
        ]
        for label, k in [("Эталон", "secu_table"), ("Тест", "secu_test")]
    ],
    [3.4, 2, 2, 2.7, 3, 3.3],
)
trial = load("archive/validation.json")
line(
    f"На промежуточной проверке F1 для CPA составила {fmt(trial['cpa']['f1'])}. При разногласии исходный пропуск сохранялся даже при наличии одного подтверждённого свойства. Теперь решение можно восстановить при единственном совместимом кандидате с оценкой от 100 баллов и экземплярами в графе. Правило сработало {audit['secu_table']['cpa'].get('graph_resolved', 0)} раз."
)
line(
    f"При очистке изменилось {num(diag['secu_table']['modified_cells'])} ячеек размеченной и {num(diag['secu_test']['modified_cells'])} ячеек тестовой части. В записях с конфликтом имени и кода защитное правило сохранило {num(diag['secu_table']['evidence'].get('key_protected', 0))} исходных кодов на размеченных таблицах. При недостатке данных возможна потеря правильных ответов."
)
line(
    "Правила отлаживались на доступной разметке Secu-Table. Поэтому результаты для этих 76 таблиц характеризуют разработанную систему на известном наборе. Для оценки переноса на новые таблицы необходим отдельный набор с проверенными ответами.",
    11,
)
page("14. Дополнительная проверка")
ext = load("external/metrics.json")
cost = load("external/usage.json")
rec = load("reconciliation.json")
labeled = load("secu_table/decisions.json")
unlabeled = load("secu_test/decisions.json")
line(
    f"В описании Secu-Table указаны 55 тыс. и 1 млн строк. В полученном архиве без заголовков подсчитано {num(sum(t['rows'] for t in labeled))} и {num(test['rows'])} строк, {num(sum(t['columns'] for t in labeled))} и {num(sum(t['columns'] for t in unlabeled))} столбцов. Число файлов совпало с заданием. Обработаны обе части целиком.",
    11,
)
heading("Новые таблицы MammoTab", 2)
line(
    "На 20 отдельных таблицах (по две из каждой группы размеров, seed 20261227) сравниваются два запуска. Прежде использовался готовый граф. Теперь индекс дополнен по текстам обеих выборок и связям графа до открытия эталонов при оценке. Изменились и правила выбора. Это повторный опыт на известных таблицах."
)
grid(
    [["Вариант", "Верно", "Целей", "P", "R", "F1"]]
    + [
        [
            name,
            num(m["correct"]),
            num(m["targets"]),
            fmt(m["precision"]),
            fmt(m["recall"]),
            fmt(m["f1"]),
        ]
        for name, m in [
            ("Основной", w),
            ("20 ранее", load("archive/b339ecf/external.json")),
            ("20 теперь", ext),
        ]
    ],
    [3.7, 2.4, 2.4, 2.6, 2.6, 2.7],
)
line(
    f"В отдельной серии обработано {num(ext['predictions'])} ячеек. Затрачено {num(cost['calls'])} вызовов, {num(cost['tokens'])} токенов и {fmt(cost['elapsed_seconds'], 1)} с сверх затрат раздела 10. Из {rec['external']['known'] - rec['external']['nil']} позиций с QID индекс покрывает {rec['external']['covered']}. С учётом NIL достижимы максимум {rec['external']['covered'] + rec['external']['nil']} верных ответов. В основной итог эти таблицы не включены."
)
heading("Связь ячейки и класса первого столбца", 2)
line(
    f"Шаблон SEPSES cwe-xml.rml задаёт объект ApplicablePlatform для CEA. Класс CWE относится к субъекту связи hasApplicablePlatform. SPARQL подтвердил {num(rec['platforms'])} пар в графе. В subjects.csv сохранены оба URI и тип столбца."
)
grid(
    [["Secu-Table", "Проверено", "Совпало", "Нет типа", "Конфликт"]]
    + [
        [title]
        + [
            num(rec[key].get(k, 0))
            for k in ("checked", "aligned", "missing", "conflict")
        ]
        for title, key in [("Разметка", "secu_table"), ("Тест", "secu_test")]
    ],
    [4.4, 3.2, 3, 2.8, 3],
)
line(
    f"Для сравнения со схемой 2019 года в legacy/cta.csv заменено только написание ApplicablePlatform на AplicablePlatform. При строгой проверке этой выгрузки F1 равна {fmt(rec['legacy_cta']['f1'])}. Основная выгрузка и эталоны сохранены без такой замены."
)
line(
    f"В abstentions.csv записаны причины отказов CEA. В reconciliation.json независимо пересчитаны показатели по известным меткам. Для {num(test['tables'])} таблиц нет полных эталонов."
)
page("15. Контроль качества и затрат")
checks = load("robustness.json")
profile = checks["sample"]
heading("Проверка на части тестовых данных Secu-Table", 2)
line(
    "Из тестового архива выбраны 10 таблиц генератором с seed 817. По исходным значениям первой строки и схемам SEPSES отдельно размечены читаемые ключи, тип ключевого столбца, а для CVE также класс и свойство References. Один неоднозначный ключ исключён. Ответы агентов не использовались при составлении контрольных меток."
)
grid(
    [["Задача", "Верно", "Целей", "P", "R", "F1"]]
    + [
        [
            task.upper(),
            str(v["correct"]),
            str(v["targets"]),
            fmt(v["precision"]),
            fmt(v["recall"]),
            fmt(v["f1"]),
        ]
        for task, v in checks["manual"].items()
    ],
    [3.7, 2.5, 2.4, 2.6, 2.6, 2.6],
)
line(
    "Это локальная проверка выбранных полей. Она не даёт официальной оценки тестовой части. Исходные контрольные метки доступны в results/manual_reference.json. Правила учёта NIL приведены в разделе 12."
)
heading("Чувствительность к составу выборки", 2)
line(
    f"По {num(profile['replicates'])} повторным выборкам таблиц с возвращением внутри каждой группы размеров получен 95-процентный интервал F1 от {fmt(profile['interval'][0])} до {fmt(profile['interval'][1])}. Среднее по таблицам равно {fmt(profile['macro'])}. Интервал условен для изученной выборки и фиксированного графа."
)
line(
    f"Квартили числа строк составляют {', '.join(fmt(x, 1) for x in profile['rows'])}. Для столбцов получены значения {', '.join(fmt(x, 1) for x in profile['columns'])}. В robustness.json сохранены гипотезы агента о тематике столбцов по группам размеров. Состав тем полного корпуса неизвестен."
)
heading("Стоимость повторного расчёта", 2)
costs = list(checks["cost"].values())
line(
    f"По шести сериям выполнено {num(sum(x['calls'] for x in costs))} новых запросов и {num(sum(x['cached'] for x in costs))} чтений из кэша. Новые вызовы потребовали {num(sum(x['tokens'] for x in costs))} токенов. В сохранённых ответах учтено ещё {num(sum(x['cached_tokens'] for x in costs))} токенов исходных запросов и ответов. Повторно они не генерировались."
)
line(
    "В каждом ledger.jsonl сохранены отметки UTC, идентификаторы и затраты. При продолжении незавершённой серии времена этапов суммируются без простоя между запусками. Время полного запуска без кэша по этим данным не оценивалось."
)
partial = load("partial_run.json")
line(
    f"Отдельная попытка полного расчёта без кэша прервана. До остановки записано {num(sum(v['tokens'] for v in partial.values()))} токенов за {fmt(sum(v['seconds'] for v in partial.values()) / 60, 1)} мин. Запросов без подтверждённого ответа – {partial['mammotab']['unconfirmed']}. Эти данные исключены из итоговых метрик.",
    10,
)
page("16. Дополнительная привязка к Wikidata")
wk = load("secu_wiki/metrics.json")
wu = load("secu_wiki/usage.json")
line(
    "В Secu-Table есть отдельная разметка Wikidata. Она охватывает 75 из 76 таблиц с эталонами. В cea_target.csv заданы 1 038 координат, включая 376 заголовков и 662 значения. Нулевая строка здесь соответствует заголовку исходного CSV. Для SEPSES нулевая строка соответствует первой строке данных."
)
heading("Подготовка и поиск", 2)
line(
    f"Координаты взяты из файла целей. Контекст и значения взяты из очищенных таблиц SEPSES. Изменено {details['modified']} целевых значений. Поиск по тексту при подготовке дал {sum(details['historical'].values())} кандидатов, из них {details['historical']['ok']} прошли проверку редакции на конец 20.07.2024 и наличия английской метки."
)
line(
    f"Для 75 таблиц получено {wm['unique_plans']} разных цепочек планирования. Аннотатор видит объём, пропуски и примеры строк, запрашивает данные графа и выбирает поиск по метке или с псевдонимами. В {wm['reviewed']} случаях проверяющий видел значение, именованные поля строки либо заголовки и примеры, исходный ответ и до двух альтернатив. Допустимы сохранение ответа и отказ."
)
grid(
    [["Этап", "Верно", "Целей", "Precision", "Recall", "F1"]]
    + [
        [
            name,
            num(x["correct"]),
            num(x["targets"]),
            fmt(x["precision"]),
            fmt(x["recall"]),
            fmt(x["f1"]),
        ]
        for name, x in [("До", wk["before"]), ("После", wk["after"])]
    ],
    [2.6, 2.5, 2.5, 3.2, 2.8, 2.8],
)
line(
    f"Исправлено {wk['fixed']} ошибок, потеряно {wk['regressed']} верных ответов. В {wm.get('initial_outside_top_two', 0)} случаях исходная сущность была ниже второй позиции. Вариант сохранения всегда доступен под переменной буквой. Его выбрали {wm.get('kept_outside_top_two', 0)} раз в этих случаях."
)
heading("Затраты нового опыта", 2)
line(
    f"На CPU в два потока выполнено {wu['calls']} вызовов модели, вход {num(wu['input'])} токенов, выход {wu['output']}. Вызовы заняли {fmt(wu['seconds'], 1)} с, весь этап занял {fmt(wu['elapsed_seconds'], 1)} с. Ещё {wu['cache_hits']} ответов получено из кэша."
)
line(
    "По всем 1 554 таблицам расчёт SEPSES представлен в all_tables_coverage.csv. Для 1 478 тестовых таблиц в архиве нет опубликованного набора целей Wikidata и полных эталонных ответов. Дополнительная оценка не переносится на них.",
    11,
)
page("17. Эффект самокоррекции")
from scripts.figures import comparison

series = (
    [("MammoTab CEA", fullsample)]
    + [(label, exp[key]) for label, key in cases[1:]]
    + [("Secu Wikidata", wk)]
)
line(
    "Для каждой задачи сопоставлены одни и те же размеченные позиции. Слева указаны результаты аннотатора, справа результаты после проверки. Три строки Secu без пометки Wikidata относятся к SEPSES."
)
grid(
    [["Задача", "P до", "R до", "F1 до", "P после", "R после", "F1 после"]]
    + [
        [label]
        + [
            fmt(x[stage][metric])
            for stage in ("before", "after")
            for metric in ("precision", "recall", "f1")
        ]
        for label, x in series
    ],
    [3.8] + [2.1] * 6,
)
comparison(series)
pic("comparison.png")
line("Рисунок 3. Изменение F1 по задачам", 11, False, True)
grid(
    [["Задача", "Исправлено", "Ухудшено", "Прирост верных"]]
    + [
        [label, str(x["fixed"]), str(x["regressed"]), str(x["fixed"] - x["regressed"])]
        for label, x in series
    ],
    [4.6, 3.8, 3.5, 4.5],
)
line(
    f"На основной выборке MammoTab изменение F1 составило {delta(fullsample['after']['f1'] - fullsample['before']['f1'])}. После проверки верны {num(fullsample['after']['correct_nil'])} отказов и {num(fullsample['after']['correct'] - fullsample['after']['correct_nil'])} привязок к сущностям. Вклад NIL зависит от состава выборки."
)
line(
    "В обеих ветвях Wikidata сначала фиксируются исходные ответы для всех целей. Затем модель выбирает действие для спорных случаев. Неизменённые ответы также входят в оценку. Оценивается весь механизм проверки, включая повторный поиск.",
    11,
)
page("18. MammoTab с полной разметкой")
line(
    "Из исходного архива извлечены отдельные таблицы, перечень целей и разметка. Применены границы десяти групп по размеру исходных CSV. Внутри каждой группы таблицы упорядочены по имени. Отбор без возвращения выполнен генератором с начальным значением 20250720. С прежними 500 таблицами совпадает одна таблица."
)
with Path("results/complete/sample_validation.csv").open() as f:
    verified = list(csv.DictReader(f))
grid(
    [["Группа", "Доступно", "Отобрано", "Цели", "QID", "NIL"]]
    + [
        [str(i), num(n), str(len(group))]
        + [num(sum(int(x[k]) for x in group)) for k in ("targets", "qid", "nil")]
        for i, n in enumerate(selection["available"], 1)
        for group in [[r for r in verified if int(r["decile"]) == i]]
    ],
    [2.4, 3.2, 3.2, 2.6, 2.6, 2.4],
)
line(
    f"Для каждой таблицы сопоставлены множества координат и исключены дубликаты. В {fullsample['only_nil']} таблицах все ответы равны NIL. Доля NIL равна {pct(fullsample['nil'] / fullsample['after']['targets'])}. Отбор по полноте разметки ограничивает перенос выводов на весь корпус.",
    11,
)
heading("От контекста к решению", 2)
line(
    f"При подготовке по тексту целей проверено {num(sum(fullsample['historical'].values()))} дополнительных кандидатов. В граф добавлено {num(fullsample['historical']['ok'])} исторических записей. Для {num(fullsample['covered'])} из {num(fullsample['qid'])} целей с QID ожидаемая сущность есть в индексе."
)
line(
    f"Аннотатор видит примеры значений и соседей по строке, а затем получает от инструмента категорию и примеры из графа. Проверяющий обработал {num(mm['reviewed'])} позиций. Он видит исходный ответ, соседние поля, тип столбца, метки и описания кандидатов. Одинаковые запросы могут использовать общее решение."
)
line(
    f"Выполнено {num(fullcost['calls'])} новых запросов, вход {num(fullcost['input'])}, выход {num(fullcost['output'])} токенов. Модель заняла {fmt(fullcost['seconds'], 1)} с, весь этап {fmt(fullcost['elapsed_seconds'], 1)} с. Сохранённые ответы внутри этапа повторно применены {num(fullcost['reuse'])} раз.",
    11,
)
page("18.1. Сохранение точных совпадений")
line(
    "Если исходная ссылка осталась первой в расширенном поиске и сходство названия или псевдонима равно 100, сохраняется эта ссылка, в том числе при равенстве баллов. Иначе принимается выбор проверяющего. Для BRFC в 5B7BLEIA [0, 1] сохранён Q19446 вместо предложенного NIL. Правило работает без эталонов по журналу, дополнительных вызовов модели нет.",
    11,
)
grid(
    [["Таблицы", "Целей", "До", "Выбор LLM", "Итог"]]
    + [[label, num(v["after"]["targets"])] + [num(v[k]["correct"]) for k in ("before", "reviewer", "after")]
       for label, v in [("Разработка, 150", fullsample["splits"]["development"]),
                        ("Проверка, 350", fullsample["splits"]["check"]), ("Все 500", fullsample)]],
    [4.3, 3, 2.7, 3.5, 2.9],
)
line(
    f"В трёх правых столбцах указано число совпадений. Первые 150 таблиц по SHA-256 имени без расширения использованы при выборе правила. Остальные входят в ранее изученную выборку. Восстановлено {num(fullsample['retained'])} исходных решений. F1 без ограничения равна {fmt(fullsample['reviewer']['f1'])}, с ним {fmt(fullsample['after']['f1'])}.",
    11,
)
heading("Как читать журнал", 2)
line("В results/complete/before/cea.csv записан ответ аннотатора. В reviewer/cea.csv и поле after журнала reviews.jsonl сохранён выбор проверяющего. В retained.csv перечислены отменённые замены. В итоговом cea.csv уже применено правило. Эталоны используются при оценке итоговых ответов.")
line(
    f"Относительно выбора проверяющего прирост составил {fullsample['after']['correct'] - fullsample['reviewer']['correct']} совпадений. Относительно аннотатора исправлено {fullsample['fixed']} ошибок и потеряно {fullsample['regressed']} верных решений. Правило уменьшило потери, но исходная F1 аннотатора осталась выше."
)
heading("Когда ограничение не помогает", 2)
line("У короткого обозначения NP в S6QSAWUW [5, 3] два кандидата получили по 100 баллов. Проверяющий верно предложил NIL. Правило сохранило первую ссылку Q7261255, которая оказалась ошибочной. Точное написание не гарантирует совпадения смысла.")
line("Если первичный ответ NIL, ограничение не применяется. Для Khabarovsk, Soviet Union в CDL2OQTS [14, 3] принята верная ссылка Q4454. Для Saint Mary’s в NTAH9H6E [4, 4] принята ошибочная Q345 вместо NIL. Эти примеры позволяют проверить обе стороны изменения по changes.csv.")
heading("Границы сравнения", 2)
line("Состав таблиц, граф, порядок кандидатов и ответы модели одинаковы. Изменено только правило принятия решения. Сопоставление на 350 таблицах показывает эффект вне группы разработки внутри этой выборки. Для оценки переноса на другие данные нужен новый набор таблиц.")
page("19. Разделение режимов проверки")
heading("Независимость начального решения CPA", 2)
line(
    "Режим без проверки получает первичные CEA и CTA. Режим с проверкой использует исправленные результаты. Для каждой пары в isolated_pairs.csv отдельно приведены класс и предикат обеих ветвей. Сравнение учитывает весь механизм проверки, включая расширение поиска и программные правила."
)
with Path("results/secu_table/isolated_pairs.csv").open() as f:
    pairs = list(csv.DictReader(f))
line(
    f"На {len(pairs)} уникальных размеченных парах класс CTA менялся в {sum(x['primary_class'] != x['reviewed_class'] for x in pairs)} случаях. Предикат CPA менялся в {sum(x['primary_property'] != x['reviewed_property'] for x in pairs)} случаях. Для независимого контроля тест заново строит первичные CTA и CPA из первичных CEA и журнала аннотатора. Любой вызов проверяющего прерывает тест."
)
heading("Что изменилось в Secu-Table Wikidata", 2)
grid(
    [["Группа", "Цели", "Верно до", "Верно после"]]
    + [
        [label, str(v["n"]), str(v["before"]), str(v["after"])]
        for label, k in [
            ("Заголовки", "headers"),
            ("Значения", "values"),
            ("Из них очищено", "modified_cells"),
        ]
        for v in [details[k]]
    ],
    [5.6, 3.0, 3.5, 4.3],
)
line(
    "В пробном запуске Secu-Table модель выбрала A в 900 из 904 проверок и ни разу не выбрала K. Затрачено 166 977 токенов за 764,2 с. В итоговом опыте исходный ответ и альтернативы получили одинаковый формат, буквы назначены перестановкой по содержимому. Смена модели также влияет на сравнение с fda1f68."
)
heading("Разбор ошибок новой выборки", 2)
from scripts.case_notes import examples as error_examples

for note in error_examples():
    line(note, 11)
page("20. Воспроизведение и выводы")
line(
    "Локальная модель работает на CPU в два потока, выгрузка на GPU отключена. В сборке Windows x64 находятся Python, модель, библиотеки, графы и данные. После распаковки команды работают локально. При установке из GitHub потребуется однократная загрузка источников и модели. Для текущей проверки достаточно команды verify."
)
grid(
    [
        ["Команда из корня проекта", "Действие"],
        ["run_local.cmd demo", "Показ результатов без модели"],
        ["run_local.cmd verify", "Проверка файлов, графа и тестов"],
        ["run_local.cmd fresh", "Новый расчёт всех вариантов"],
        ["run_local.cmd resume", "Продолжение с кэшем запросов"],
        ["run_local.cmd evaluate", "Пересчёт метрик по CSV"],
        ["run_local.cmd report", "Обновление отчёта и диаграмм"],
        ["run_local.cmd smoke", "Пробный запрос к каждому агенту"],
    ],
    [7.2, 9.2],
)
heading("Выводы", 2)
line(
    f"Обработаны 500 полностью размеченных таблиц MammoTab и все 1 554 таблицы Secu-Table. На основной выборке F1 составила {fmt(fullsample['after']['f1'])}, её изменение после проверки равно {delta(fullsample['after']['f1'] - fullsample['before']['f1'])}. На прежних 500 таблицах F1 равна {fmt(w['f1'])}. Прямое сравнение ограничено различиями выборок, индекса и обработки контекста."
)
line(
    "Изменение F1 относительно варианта без модели на Secu-Table составило "
    + ", ".join(
        label.split()[-1]
        + " "
        + delta(exp[key]["after"]["f1"] - exp[key]["controls"]["rules"]["f1"])
        for label, key in cases[1:]
    )
    + ". Модель не даёт одинакового выигрыша во всех задачах. Сравнение с программным вариантом показывает эффект всей схемы принятия решений."
)
heading("Источники и материалы", 2)
for title, url in [
    ("Результаты SemTab", "https://ceur-ws.org/Vol-4144/om2025-SemTab-paper0.pdf"),
    ("Правила SemTab-2025", "https://sem-tab-challenge.github.io/2025/"),
    ("MammoTab", "https://zenodo.org/records/16562700"),
    ("Secu-Table", "https://huggingface.co/datasets/jiofidelus/SecuTable"),
    ("Схемы SEPSES", "https://github.com/sepses/cyber-kg-converter"),
    ("Архив ревизий", "https://www.mediawiki.org/wiki/API:Revisions"),
    ("Код и результаты", "https://github.com/JefTheMax/semtab-2025-agents"),
]:
    p = line(title + " · " + url, 10)
    p.alignment = 0
    p.paragraph_format.space_after = Pt(3)
Path("report").mkdir(exist_ok=True)
d.save("report/Отчёт.docx")
