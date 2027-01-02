"""Рисунки из измеренных данных для Word и README."""

from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

DIR = Path("report/figures")
BLUE = "#174d70"
GREEN = "#007460"
GRAY = "#485767"
INK = "#152938"


@lru_cache
def font(size, bold):
    for path in (
        ("arialbd.ttf", "DejaVuSans-Bold.ttf")
        if bold
        else ("arial.ttf", "DejaVuSans.ttf")
    ):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            pass
    raise OSError("Arial or DejaVu Sans required")


def canvas(h):
    DIR.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (1600, h), "white")
    return image, ImageDraw.Draw(image)


def label(d, x, y, text, size=36, bold=False, color=INK, anchor="mm"):
    d.text((x, y), str(text), fill=color, font=font(size, bold), anchor=anchor)


def flow():
    im, d = canvas(732)

    def box(x, y, w, title, sub, color=BLUE):
        d.rounded_rectangle((x, y, x + w, y + 134), radius=14, outline=color, width=4)
        label(d, x + w / 2, y + 45, title, 38, True, color)
        label(d, x + w / 2, y + 93, sub, 32)

    def arr(x, y, xx, yy, both=False):
        dx, dy = (xx - x) / max(1, abs(xx - x)), (yy - y) / max(1, abs(yy - y))
        d.line((x, y, xx, yy), INK, 5)
        for px, py, k in [(xx, yy, 1)] + ([(x, y, -1)] if both else []):
            d.polygon(
                [
                    (px, py),
                    (px - k * dx * 20 - dy * 11, py - k * dy * 20 + dx * 11),
                    (px - k * dx * 20 + dy * 11, py - k * dy * 20 - dx * 11),
                ],
                fill=INK,
            )

    box(8, 12, 440, "Исходные CSV", "Строки и столбцы")
    box(578, 12, 440, "Предобработка", "Очистка и контекст")
    box(1148, 12, 440, "Аннотатор", "Первичный выбор")
    arr(449, 79, 576, 79)
    arr(1019, 79, 1146, 79)
    box(8, 290, 440, "Локальные графы", "Wikidata и SEPSES", GREEN)
    box(578, 290, 440, "Инструменты", "Поиск, SPARQL, факты", GREEN)
    box(1148, 290, 440, "Проверяющий", "Смена порядка ответов")
    arr(449, 357, 576, 357, True)
    arr(1019, 357, 1146, 357, True)
    arr(1368, 147, 1368, 288)
    d.line((1175, 147, 1175, 212, 952, 212, 952, 288), fill=INK, width=5)
    arr(1175, 212, 1175, 147)
    arr(952, 212, 952, 288)
    label(
        d, 797, 475, "Оба агента получают результаты запросов к графам", 34, False, GRAY
    )
    box(1148, 570, 440, "Экспорт", "Полные ответы и цели")
    box(578, 570, 440, "Оценка", "Precision, Recall, F1")
    box(8, 570, 440, "Эталонные ответы", "Только для сравнения", GRAY)
    arr(1368, 425, 1368, 568)
    arr(1146, 637, 1021, 637)
    arr(449, 637, 576, 637)
    im.save(DIR / "flow.png")


def scores(metrics, keys):
    im, d = canvas(690)
    colors = [BLUE, GREEN, "#98512a"]
    for i, title in enumerate(("Precision", "Recall", "F1")):
        x = 369 + i * 350
        d.rectangle((x, 14, x + 36, 50), fill=colors[i])
        label(d, x + 54, 31, title, 35, True, anchor="lm")
    for i, (name, key) in enumerate(keys):
        y = 108 + i * 148
        label(d, 8, y + 40, name, 34, True, anchor="lm")
        for j, metric in enumerate(["precision", "recall", "f1"]):
            v = metrics[key][metric]
            x = 350 + int(1030 * v)
            top = y + 40 * j
            d.rectangle((350, top - 13, x, top + 13), fill=colors[j])
            label(d, x + 18, top, f"{v:.4f}".replace(".", ","), 31, anchor="lm")
    im.save(DIR / "metrics.png")


def comparison(series):
    im, d = canvas(530)
    for i, (name, x) in enumerate(series):
        y = 75 + i * 95
        label(d, 10, y + 15, name, 34, True, anchor="lm")
        for j, (stage, color, title) in enumerate(
            [("before", BLUE, "До проверки"), ("after", GREEN, "После проверки")]
        ):
            if not i:
                label(d, 500 + j * 550, 23, title, 34, True, color)
            v = x[stage]["f1"]
            right = 365 + int(1030 * v)
            top = y + 36 * j
            d.rectangle((365, top - 12, right, top + 12), fill=color)
            label(d, right + 16, top, f"{v:.4f}".replace(".", ","), 30, anchor="lm")
    im.save(DIR / "comparison.png")
