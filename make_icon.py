"""Dessine l'icône (icon.ico et icon.png) : une bulle de texte à deux couettes, avec trois notes de piano-roll.

Il faut Pillow :  python make_icon.py
"""
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
TEAL, DEEP, TIE, PAPER = "#39C5BB", "#1E9C93", "#E8467C", "#F4FBFA"

# Grandes tailles, sur une grille de 256. Petites tailles : au pixel près, sinon les notes deviennent floues.
LARGE = dict(grid=256, bubble=(60, 20, 196, 168), radius=40, pointer=[(102, 160), (150, 160), (102, 212)],
             notes=[(86, 56, 124, 74), (118, 85, 170, 103), (86, 114, 138, 132)], note_radius=4,
             tie=[(42, 34), (70, 28), (76, 70), (48, 76)],
             tail=[[(50, 46), (-12, 82), (-2, 190), (24, 250)], [(24, 250), (56, 206), (46, 124), (68, 80)]])
SMALL = {
    16: dict(grid=16, bubble=(4, 1, 12, 11), radius=2.4, pointer=[(6, 10), (9, 10), (6, 13)],
             notes=[(5, 3, 8, 4), (8, 5, 11, 6), (5, 7, 9, 8)], note_radius=0, tie=[(2, 2), (4, 2), (4, 5), (2, 5)],
             tail=[[(3, 3), (-1, 5), (0, 12), (1.4, 16)], [(1.4, 16), (3.4, 12), (3, 8), (4, 5)]]),
    20: dict(grid=20, bubble=(5, 1, 15, 14), radius=3, pointer=[(8, 13), (12, 13), (8, 17)],
             notes=[(6, 3, 9, 5), (10, 6, 14, 8), (6, 9, 11, 11)], note_radius=0, tie=[(3, 2), (5, 2), (5, 6), (3, 6)],
             tail=[[(4, 3), (-1, 6), (0, 15), (2, 20)], [(2, 20), (4.4, 16), (3.8, 10), (5, 6)]]),
    24: dict(grid=24, bubble=(6, 2, 18, 16), radius=3.6, pointer=[(10, 15), (14, 15), (10, 20)],
             notes=[(8, 5, 12, 7), (11, 8, 16, 10), (8, 11, 13, 13)], note_radius=0,
             tie=[(4, 3), (6, 3), (6, 7), (4, 7)],
             tail=[[(5, 4), (-1, 7), (0, 18), (2.4, 24)], [(2.4, 24), (5.4, 19), (4.6, 12), (6, 7)]]),
    32: dict(grid=32, bubble=(8, 2, 24, 21), radius=5, pointer=[(13, 20), (19, 20), (13, 27)],
             notes=[(11, 6, 16, 9), (15, 10, 21, 13), (11, 14, 18, 17)], note_radius=0,
             tie=[(5, 4), (8.4, 3.4), (9, 9), (5.6, 9.6)],
             tail=[[(6, 6), (-1.6, 10), (-0.4, 24), (3, 31.4)], [(3, 31.4), (7, 26), (5.8, 16), (8, 10)]]),
}


def curve(points, steps=60):
    """Courbe de Bézier cubique, en suite de points."""
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = points
    for i in range(steps + 1):
        t = i / steps
        a, b, c, d = (1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3
        yield a * x0 + b * x1 + c * x2 + d * x3, a * y0 + b * y1 + c * y2 + d * y3


def draw(size: int) -> Image.Image:
    s = SMALL.get(size, LARGE)
    zoom = 16 if size < 128 else 8                      # dessiné en grand puis réduit : bords lisses
    image = Image.new("RGBA", (size * zoom, size * zoom))
    pen, unit = ImageDraw.Draw(image), size * zoom / s["grid"]

    def shape(points, color, mirror=False):
        pen.polygon([((s["grid"] - x if mirror else x) * unit, y * unit) for x, y in points], fill=color)

    tail = [p for part in s["tail"] for p in curve(part)]
    for mirror in (False, True):
        shape(tail, DEEP, mirror)
    pen.rounded_rectangle([v * unit for v in s["bubble"]], s["radius"] * unit, fill=TEAL)
    shape(s["pointer"], TEAL)
    for mirror in (False, True):
        shape(s["tie"], TIE, mirror)
    for x0, y0, x1, y1 in s["notes"]:
        pen.rounded_rectangle([x0 * unit, y0 * unit, x1 * unit - 1, y1 * unit - 1], s["note_radius"] * unit, fill=PAPER)
    return image.resize((size, size), Image.BOX if size in SMALL else Image.LANCZOS)


if __name__ == "__main__":
    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    images = [draw(size) for size in sizes]
    images[-1].save(HERE / "icon.ico", sizes=[(s, s) for s in sizes], append_images=images[:-1])
    images[-1].save(HERE / "icon.png")
    draw(96).save(HERE / "about.png")               # fenêtre « À propos »
    print("icon.ico,", (HERE / "icon.ico").stat().st_size, "octets")
