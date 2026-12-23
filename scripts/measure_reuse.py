"""Measure shared output instructions and local OOXML work. Never make a network request."""

import json
from io import BytesIO
from time import perf_counter

from pptx import Presentation
from pptx.util import Inches

from futurepaste.documents import PowerPoint, targets
from futurepaste.intelligence import encode, instruction


def measure(count):
    p = Presentation()
    for i in range(count):
        slide = p.slides.add_slide(p.slide_layouts[6])
        for j in range(2):
            slide.shapes.add_textbox(Inches(1), Inches(1 + j), Inches(6), Inches(0.7)).text = [
                "Score",
                "Conclusion",
            ][j]
    out = BytesIO()
    p.save(out)
    raw = out.getvalue()
    a = PowerPoint()
    t = perf_counter()
    index = a.inspect(raw)
    items = targets(index)
    selections = [
        dict(anchor=k, format="Percentage" if v["text"] == "Score" else "Comparison sentence")
        for k, v in items.items()
    ]
    payload = instruction(
        dict(instruction="Report Model B test accuracy and compare with A.", targets=json.dumps(selections))
    )
    payload.update(conditions=["Final test only"], source="Final test: Model B at 89%. Model A at 91%.")
    wire = encode(payload, 4000).encode()
    inspect_ms = round(1000 * (perf_counter() - t))
    edits = {
        k: "89%" if v["text"] == "Score" else "Model B (89%) trails Model A (91%)."
        for k, v in items.items()
    }
    t = perf_counter()
    result = a.render(raw, index, edits)
    render_ms = round(1000 * (perf_counter() - t))
    assert {k: v["text"] for k, v in targets(a.inspect(result)).items()} == edits
    print(
        count,
        "slides,",
        len(items),
        "targets,",
        len(payload["outputs"]),
        "slots,",
        len(wire),
        "bytes of variable JSON,",
        len(raw),
        "file bytes,",
        inspect_ms,
        "ms inspection,",
        render_ms,
        "ms render",
    )

    return wire


if __name__ == "__main__":
    bodies = [measure(n) for n in (1, 10, 100)]
    assert len(set(bodies)) == 1
