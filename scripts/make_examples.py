"""Rebuild the two original, synthetic PowerPoint fixtures with layered landscape artwork."""

import base64
import math
import random
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw

from futurepaste.layout import deck


def landscape(w, h, card):
    scale = 6
    paper = "#F9F6DF" if card else "#073E36"
    ink = "#113F35" if card else "#E0FE85"
    im = Image.new("RGB", (w * scale, h * scale), paper)
    draw = ImageDraw.Draw(im)
    rng = random.Random(7)

    def pts(coords):
        return [(round(x * scale), round(y * scale)) for x, y in coords]

    def poly(coords, color):
        draw.polygon(pts(coords), fill=color)

    def line(coords, color, weight=0.65):
        draw.line(pts(coords), fill=color, width=round(weight * scale), joint="curve")

    def disc(x, y, r, color):
        draw.ellipse(pts([(x - r, y - r), (x + r, y + r)]), fill=color)

    # Rising sun and light bands above an alpine lake
    x, y, r = (221, 89, 17) if card else (279, 96, 30)
    if not card:
        for i in range(41):
            disc(rng.uniform(195, 348), rng.uniform(37, 107), rng.uniform(0.2, 0.67), "#80B78C")
    disc(x, y, r, "#FFB948" if card else "#E8FA85")
    for dx, dy, length in [(-43, -5, 21), (-34, -8, 6), (11, 2, 37), (19, 5, 22), (22, 8, 7)]:
        line([(x + dx, y + dy), (x + dx + length, y + dy)], paper, 1.1)
    for dx, dy, span in [(-37, -20, 3), (-21, -30, 4), (-13, -21, 2.2)]:
        if not card:
            line(
                [(x + dx - span, y + dy), (x + dx, y + dy + span * 0.48), (x + dx + span, y + dy - 0.6)],
                "#DAEBC8",
                0.8,
            )

    colors = (
        ["#D3DF8C", "#98C684", "#52A583", "#268570", "#0F5B50", "#093D39"]
        if card
        else ["#A1CE88", "#58AC8A", "#238576", "#0F6A5D", "#064E46", "#032F2D"]
    )

    def hill(coords, c):
        poly([(0, h), *[(a * w, b * h) for a, b in coords], (w, h)], c)

    hill(
        [
            (0, 0.96),
            (0.38, 0.85),
            (0.52, 0.68),
            (0.55, 0.69),
            (0.67, 0.53),
            (0.73, 0.58),
            (0.77, 0.55),
            (0.81, 0.61),
            (0.91, 0.48),
            (1, 0.52),
        ],
        colors[0],
    )
    hill(
        [
            (0, 0.87),
            (0.33, 0.88),
            (0.49, 0.73),
            (0.55, 0.72),
            (0.65, 0.62),
            (0.71, 0.61),
            (0.79, 0.69),
            (0.86, 0.61),
            (0.89, 0.62),
            (0.98, 0.48),
            (1, 0.44),
        ],
        colors[1],
    )
    hill(
        [
            (0, 0.96),
            (0.46, 0.83),
            (0.57, 0.71),
            (0.64, 0.68),
            (0.72, 0.73),
            (0.84, 0.68),
            (0.91, 0.6),
            (1, 0.55),
        ],
        colors[2],
    )
    hill(
        [(0, 0.82), (0.2, 0.88), (0.4, 0.91), (0.55, 0.8), (0.68, 0.77), (0.83, 0.74), (1, 0.59)], colors[3]
    )
    # Water with small reflections
    poly(
        [(w * 0.45, h * 0.76), (w * 0.89, h * 0.76), (w * 0.59, h), (w * 0.2, h)],
        "#9ACDA1" if card else "#65B9A3",
    )
    for _ in range(40):
        a, b = rng.uniform(0.35, 0.78) * w, rng.uniform(0.77, 0.97) * h
        line([(a, b), (a + rng.uniform(1, 14), b)], rng.choice([colors[2], colors[1], "#CFEDAC"]), 0.44)
    hill(
        [(0, 0.81), (0.12, 0.79), (0.34, 0.85), (0.53, 0.78), (0.71, 0.82), (0.44, 0.91), (0.5, 1), (1, 1)],
        colors[4],
    )
    hill([(0, 1), (0.38, 1), (0.61, 0.89), (0.79, 0.83), (0.92, 0.71), (1, 0.64)], colors[4])

    def pine(x, y, height, color):
        unit = height / 10
        poly(
            [
                (x + a * unit, y + b * unit)
                for a, b in [
                    (0, -10),
                    (1.1, -6.2),
                    (0.5, -6.4),
                    (1.6, -4.1),
                    (0.97, -4.4),
                    (2.1, -1),
                    (0.17, -1.25),
                    (0.17, 0),
                    (-0.17, 0),
                    (-0.17, -1.25),
                    (-2.1, -1),
                    (-0.97, -4.4),
                    (-1.6, -4.1),
                    (-0.5, -6.4),
                    (-1.1, -6.2),
                ]
            ],
            color,
        )

    for _ in range(50):
        a = rng.uniform(0.72, 1.01)
        pine(a * w, (0.89 - (a - 0.72) * 0.62) * h, rng.uniform(0.07, 0.25) * h, colors[4])
    hill(
        [(0, 0.85), (0.12, 0.88), (0.3, 0.94), (0.42, 1), (0.54, 1), (0.69, 0.93), (0.87, 0.82), (1, 0.74)],
        colors[5],
    )
    for a, b, t in [
        (1, 0.85, 0.34),
        (0.91, 0.85, 0.27),
        (0.96, 0.8, 0.39),
        (0.83, 0.89, 0.17),
        (0.87, 0.88, 0.24),
        (0.75, 0.93, 0.14),
        (0.02, 0.93, 0.17),
        (0.07, 0.92, 0.12),
        (0.12, 0.95, 0.08),
    ]:
        pine(a * w, b * h, t * h, colors[5])
    # Event mark
    a, b = (21, 21) if card else (26, 25)
    for n in range(10):
        angle = n * math.pi / 5
        line([(a, b), (a + 6 * math.sin(angle), b + 6 * math.cos(angle))], ink, 1.85)
    if not card:
        line([(75, 119), (80, 114), (75, 114), (80, 114), (80, 119)], ink, 1)
        line([(20, 124), (81, 124)], ink, 0.45)
    stream = BytesIO()
    im.save(stream, "PNG")
    return base64.b64encode(stream.getvalue()).decode()


def example(card):
    w, h = (252, 144) if card else (352, 198)
    color = "103C33" if card else "FFFFED"

    def box(x, y, w, size, text, ink=color, field=None):
        return dict(x=x, y=y, w=w, size=size, text=text, face="Bold", color=ink, field=field)

    boxes = [
        box(32 if card else 38, 16 if card else 19, 108, 9 if card else 10, "Campus Showcase"),
        box(w - 39, 16 if card else 19, 26, 9 if card else 10, "T03", field="team_id"),
        box(
            16 if card else 20,
            50 if card else 74,
            160 if card else 320,
            16,
            "City Library Links",
            field="label" if card else "title",
        ),
    ]
    if not card:
        boxes.append(box(20, 110, 55, 9, "View demo", "E0FE85", "demo"))
    return deck(
        dict(w=w, h=h, background=landscape(w, h, card), boxes=boxes),
        [{"demo_url": "https://example.org/demo/t03"}],
    )


if __name__ == "__main__":
    for name in ("slide", "card"):
        Path(f"samples/{name}.pptx").write_bytes(example(name == "card"))
