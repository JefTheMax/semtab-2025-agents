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
scores(metrics, cases)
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
heading("Случайная выборка MammoTab", 2)
line(
    "Из центрального каталога исходного архива выделены 838 930 файлов CSV. По размеру файла корпус разбит на десять групп. Из каждой случайно выбрано 50 таблиц без возвращения. Первые 32 образуют основную часть, остальные 18 входят в контрольную. Начальное значение генератора равно 20250720."
)
line(
    "Таблицы получены отдельными диапазонами байтов. Для каждой записи проверены имя, длина и CRC. Список зафиксирован до чтения эталонов. Пересечений с двумя прежними выборками нет. Доли NIL и характеристики таблиц измерены после отбора."
)
g = sample["corpus_gt"]
grid(
    [
        ["Показатель", "Корпус", "Выборка"],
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
    f"В 500 таблицах сохранены все {num(w['predictions'])} ячеек. Распределение размеров контролируется отбором. Совпадение тематики и долей NIL с полным корпусом не гарантируется.",
    11,
)

page("2. Архитектура агентной системы")
line(
    "Две роли выполняет локальная Qwen2.5-7B-Instruct с квантизацией Q4_K_M. Сервер llama.cpp принимает запросы на 127.0.0.1:18091. Оркестратор написан на Python. Отдельные системные инструкции задают обязанности аннотатора и проверяющего."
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
    "Кандидаты найдены по тексту ячеек, названиям статей, вариантам написания и связанным объектам. При подготовке графа использован поиск по современным названиям. Для каждого кандидата получена последняя доступная редакция на 20.07.2024 до 23:59:59 UTC включительно. Названия, описания, псевдонимы и факты взяты из этой редакции."
)
basecount = sum(1 for _ in open("results/history/base.csv")) - 1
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
    "Новые объекты проверялись по расширенному списку из 25 свойств, в том числе по месту рождения, образованию, месту работы и датам. Для ранее полученных записей сохранена проекция из 13 свойств. Контроль включает хеш снимка, сверку истории и всех троек. Полный дамп не скачивался. Ограниченный состав индекса влияет на число ответов NIL."
)
heading("Предметный граф SEPSES CSKG", 2)
line(
    f"В PyOxigraph загружены две версии схемы CWE, схема CVE и проекция каталога CWE {tax['version']}. Правила SEPSES применены в части идентификаторов, классов, библиографических ссылок и отношений. Основной граф содержит {num(tax['triples'])} троек и {num(tax['references'])} библиографических записей. Индекс CVE содержит {num(tax['registry'])} кодов с типом, меткой, идентификатором и принадлежностью к каталогу."
)
line(
    f"Найдено {num(next(v for k, v in tax['counts'].items() if k.endswith('hasCWE')))} связей CVE с CWE. Запрос по цепочке от записи каталога до смежной категории вернул {num(tax['paths'])} путей. Для трёх типов связей проверено наличие типа у объекта. Обе проекции ограничены выбранными полями. Версии источников зафиксированы в config/sources.json."
)

page("4. Очистка и использование контекста")
heading("Обработка Secu-Table", 2)
line(
    "Нормализация Unicode и пробелов, удаление HTML и очистка числовых ключей сохраняют расположение строк. Следующий этап распознаёт перестановку слов по уникальному набору терминов. Для исправления длинного названия требуется сходство от 94 баллов и отрыв минимум на четыре балла. Для категорий используются ограниченные словари."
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
    "В таблице приведены числа замен после базовой нормализации. Исправленный код должен присутствовать в реестре. Недостающие цифры не достраиваются. Для выбора класса и отношения сопоставляются заголовок, профиль значений, тип субъекта, факты и ограничения схемы."
)
heading("Обработка MammoTab без заголовков", 2)
line(
    "Для отдельного текстового столбца аннотатор видит до трёх примеров из разных участков таблицы вместе с соседними значениями. Он выбирает смысловую категорию столбца. Чисто числовые значения не требуют отдельной классификации тематики. Затем по точным совпадениям рассчитывается профиль столбца по классу, занятию и виду спорта."
)
line(
    "Для каждой ячейки учитываются соседние значения строки, даты, пересечение слов с описанием и связанные сущности. При неоднозначности или пропуске запускается дополнительный поиск. Проверяющий видит до двух кандидатов с описаниями и вариант NIL."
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
    "Для каждого спорного случая порядок альтернатив определяется воспроизводимой жеребьёвкой. После первого выбора проверяющему предъявляются те же факты с циклически сдвинутыми вариантами. Предыдущий ответ ему не передаётся. Сравнение выполняется по смыслу ответов после обратного преобразования букв."
)
line(
    "При согласии принимается выбранный вариант. При расхождении сохраняется исходное решение. Для отсутствующего идентификатора Secu-Table с единственным кандидатом выполняется дополнительная проверка типа через SPARQL и отдельный вопрос о достаточности подтверждения. Если у столбца нет подходящего термина, отказ регистрируется без фиктивного выбора."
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
    f"Число проверок MammoTab, в которых модель дважды предпочла другого кандидата первому, составило {num(qa[0]['stable_alternative'])}. Отказ при обоих предъявлениях зарегистрирован {num(qa[0]['stable_abstain'])} раз. При несовпадении ответов нельзя уверенно отделить предпочтение позиции от влияния текста. Согласие также не доказывает правильность."
)
a = qa[1]
line(
    f"Для CEA Secu-Table использовано {num(a['adjudication'])} дополнительных проверок, из них положительных {num(a['confirmed'])}. Одинаковые решения на сходных признаках ограничивают независимость этих наблюдений. Поэтому отдельно измерено качество программного ранжирования без LLM."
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
    r
    for r in trace("secu_table")
    if r["table"] == "table1" and r["task"] == "cpa" and r["coords"] == [0, 2]
)
line(
    "Столбец 0 содержит ключ CWE-ID. Столбец 2 называется Weakness Abstraction. Строгое сопоставление заголовка с предикатами не даёт исходной ссылки. При повторном поиске учитываются форма значения, наличие фактов и область определения."
)
steps = [calls[k] for k in rec["steps"] + [rec["repeat"]]]
grid(
    [
        ["Этап", "Наблюдение и действие"],
        ["Постановка задачи", "Найти свойство от ключа CWE к столбцу 2."],
        [
            "Поиск меток",
            steps[1]["message"].split("label search -> ")[-1].split("\n")[0][:82],
        ],
        [
            "Проверка типа",
            "SPARQL подтверждает совместимость субъекта и строковый диапазон предиката.",
        ],
        [
            "Первый ответ",
            steps[-2]["message"].splitlines()[-1] + " → " + steps[-2]["action"],
        ],
        [
            "Перестановка",
            steps[-1]["message"].splitlines()[-1] + " → " + steps[-1]["action"],
        ],
        ["Итог", rec["after"].split("#")[-1] + " · совпадение с эталоном"],
    ],
    [4.5, 11.9],
)
line(
    "Для контроля значения в первой строке выполнен запрос к локальному хранилищу. Оценки ранжирования выражены в баллах."
)
line(
    "PREFIX cwe: <http://w3id.org/sepses/vocab/ref/cwe#>\nSELECT ?v WHERE {\n  <http://w3id.org/sepses/resource/cwe/CWE-20> cwe:abstraction ?v .\n}",
    11,
)
value = next(
    LocalGraph("graphs/sepses").query(
        f"<http://w3id.org/sepses/resource/cwe/CWE-20> <{CWE}abstraction> ?v"
    )
)["v"]
line(f"Получено значение «{value}». Для столбца 0 выбран класс CWE.")
heading("Пример CEA без информативного заголовка", 2)
with open("results/mammotab/cea.csv", encoding="utf8", newline="") as f:
    answers = {
        (Path(n).stem, int(i), int(j)): q
        for n, i, j, q, label in list(csv.reader(f))[1:]
    }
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


with open("results/mammotab/blind/cea.csv", encoding="utf8", newline="") as f:
    blind = {
        (Path(n).stem, int(i), int(j)): q
        for n, i, j, q, label in list(csv.reader(f))[1:]
    }
r = next(
    r
    for r in trace("mammotab")
    if r.get("stable")
    and r["neighbors"]
    and r["after"] != "NIL"
    and gold.get((r["table"], *r["coords"])) == r["after"]
    and len(r["alternatives"]) == 2
    and r["table"] == "YZ9SUKEE"
    and r["coords"] == [8, 1]
)
k = (r["table"], *r["coords"])
line(
    f"В {coord(k)} встречается «{tidy(raw(k))}». Метка совпала у города и фамилии. Без контекста система выбрала фамилию ({blind[k]}). В этой строке также указаны Japan и Chiba Bunka Kaikan. С учётом соседей город получил {r['alternatives'][0][2]:.0f} баллов, фамилия – {r['alternatives'][1][2]:.0f}. При обоих порядках модель выбрала город ({r['after']}). Ответ совпал с эталоном."
)
line(
    "В каждом CSV указаны имя файла, идентификатор и название. В CEA записаны индексы строки и столбца с нуля, в CTA – номер столбца с нуля, в CPA – столбец 0 и цель от 1. Для SEPSES сохранены полные URI.",
    11,
)

page("7. Метрики и итоговые результаты")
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
        for r in [metrics[key]]
    ],
    [3.9, 5.9, 2.2, 2.2, 2.2],
)
pic("metrics.png")
line("Рисунок 2 – Качество итогового аннотирования на известных целях", 10, False, True)
line(
    f"Скрипт submission.py получает координаты из отдельных файлов target до чтения правильных ответов. Для MammoTab выгружена {num(sample['request_count'])} позиция. Из них {num(sample['sample_gt']['QID'])} имеют QID, {num(sample['sample_gt']['NIL'])} имеют NIL и {num(sample['sample_gt']['UNKNOWN'])} имеют UNKNOWN. Последние исключены из основной оценки. Если считать их ошибками при подсчёте точности, F1 составит {fmt(exp['mammotab_cea']['including_unknown']['f1'])}."
)
line(
    "Для Secu-Table цели CEA есть в 76 таблицах, CTA в 75, CPA в 74. Одинаковые строки эталонов объединены по координате. Повторные предсказания запрещены. При строгом сравнении URI недостающий ответ снижает полноту. Использован локальный оценщик. Официальный сервер соревнования не применялся."
)

page("8. Сравнительные эксперименты")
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

page("9. Анализ ошибок")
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
    k
    for k, q in gold.items()
    if q != "NIL"
    and q not in good
    and answers[k] == "NIL"
    and 5 < len(raw(k)) < 35
    and raw(k).replace(" ", "").isalpha()
)
heading("Случай 1. Ограниченное покрытие", 2)
line(
    f"В {coord(k)}, записано «{tidy(raw(k))}». Эталон указывает {gold[k]}, система вернула NIL. Искомый идентификатор отсутствует среди доступных записей. Перестановка кандидатов не могла помочь. Расширение поиска по историческим псевдонимам может повысить полноту. Отказ не доказывает отсутствие объекта во всей Wikidata."
)
heading("Случай 2. Недостаток контекста", 2)
_, errors = evaluate("secu_table", "cea")
prior = {tuple(r[:-2]) for r in evaluate("secu_table", "cea", "before")[1]}
missing = next(r for r in errors if r[0] == "table4" and r[1] == 1)
line(
    f"В table4.csv, строка 1, столбец 0, отсутствует числовой ключ. Доступно только название. Сопоставление слов и приближённый поиск с порогом 92 не дали уверенной ссылки. Ожидался ресурс платформы {missing[-2].split('/')[-1]}. Для восстановления можно проверить альтернативные наименования из более ранней версии каталога."
)
heading("Случай 3. Неверная замена ключа", 2)
row = next(r for r in errors if tuple(r[:-2]) not in prior)
line(
    f"В {coord(row[:3])} первичное совпадение с кодом {row[-2].split('/')[-1]} было верным. Проверка текстовых подсказок привела к выбору {row[-1].split('/')[-1]}. При противоречии стоит разрешать замену точного кода лишь при согласии нескольких независимых полей. Даже устойчивость к порядку не гарантирует правильность."
)
heading("Случай 4. Написание класса в разных схемах", 2)
line(
    f"В table1.csv для столбца 8 ожидался AplicablePlatform с одной буквой p. В ответе указан ApplicablePlatform с двумя p. Оба варианта встречаются в загруженных версиях схемы. Получено {num(audit['mismatches'])} таких расхождений. Для устранения требуется заранее согласовать версию словаря и проверить соответствие URI. В опубликованной оценке строки сравнены строго."
)
line(
    f"CPA распознала все размеченные пары. Если включить в знаменатель точности ещё {metrics['secu_table_cpa']['unscored']} непроверяемых ответов, F1 составит {fmt(exp['secu_table_cpa']['all_rows']['f1'])}.",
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
    f"Основная серия потребовала {num(primary['tokens'])} токенов. Вместе с двумя дополнительными прогонами получено {num(full['tokens'])} токенов за {fmt(full['elapsed_seconds'] / 60, 2)} мин. Платные API не использовались. Повторное использование одинаковых запросов не расходует токены."
)
line(
    "Время LLM входит в длительность этапа, которая охватывает чтение графа, обработку строк, обращения к модели и запись результатов. Подготовка данных, запуск сервера, расчёт метрик, программные варианты без LLM и пробные запуски не включены."
)
resources = [
    usage[k]["resources"] for _, k in mainkeys + extra if usage[k].get("resources")
]
if resources:
    line(
        f"Испытания проведены на Intel Core i7-12650H и {resources[0]['gpu']}. По выборочным замерам каждые пять секунд на всей машине занято до {num(max(r['gpu_used_max_mib'] for r in resources))} МиБ видеопамяти из {num(resources[0]['gpu_total_mib'])} и до {num(max(r['ram_used_max_mib'] for r in resources))} МиБ оперативной памяти. Эти значения включают фоновые процессы.",
        11,
    )

page("11. Воспроизведение и выводы")
line(
    "В подготовленной локальной папке находятся модель, библиотеки, графы и данные. Python блокирует внешние подключения при проведении эксперимента. Сетевой доступ нужен для первоначальной подготовки новой копии. Публикация содержит инструкции по установке, код, промпты, параметры, снимок Wikidata, ответы и журналы."
)
grid(
    [
        ["Команда из корня проекта", "Действие"],
        ["run_local.cmd verify", "Проверка файлов, графа и тестов"],
        ["run_local.cmd fresh", "Новый расчёт всех вариантов"],
        ["run_local.cmd resume", "Продолжение с кэшем запросов"],
        ["run_local.cmd evaluate", "Пересчёт метрик по CSV"],
        ["python -m scripts.report", "Обновление отчёта в окружении проекта"],
    ],
    [7.2, 9.2],
)
heading("Выводы", 2)
line(
    f"Выполнено аннотирование 500 таблиц MammoTab и 1 554 таблиц Secu-Table. Для MammoTab получена F1 {fmt(w['f1'])}, для контрольной части – {fmt(exp['holdout']['after']['f1'])}. Изменение F1 относительно программного варианта с контекстом составляет {delta(w['f1'] - exp['mammotab_cea']['controls']['rules']['f1'])}. Для {num(mam['qid_targets'] - mam['eligible_qid_targets'])} ячеек с эталонным QID нужный объект отсутствовал в поисковом индексе. Следующим шагом стоит расширить поиск кандидатов по историческим названиям."
)
line(
    "Разности F1 итогового и программного вариантов для Secu-Table составили "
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
