"""The engine sees opaque, document-scoped anchors. Only an adapter interprets them."""

from collections import Counter
from io import BytesIO
from typing import Protocol
from zipfile import ZipFile

from lxml import etree
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.oxml.ns import qn

from .core import Problem, check
from .picture_parts import patch_parts, picture_item
from .word import Word


class DocumentAdapter(Protocol):
    def inspect(self, raw: bytes) -> dict: ...
    def render(self, raw: bytes, index: dict, replacements: dict[str, str | bytes]) -> bytes: ...


def color(node, default=None):
    if node is not None:
        solid = node.find(qn("a:solidFill"))
        if solid is not None:
            rgb = solid.find(qn("a:srgbClr"))
            if rgb is not None:
                value = rgb.get("val", "")
                if len(value) == 6 and all(c in "abcdefABCDEF0123456789" for c in value):
                    return "#" + value
    return default


def contents(body, is_title=False):
    """A single plain paragraph, including empty ones. Leave styled spans and fields alone."""
    ps = body.findall(qn("a:p"))
    text = "\n".join("".join(t.text or "" for t in p.iter(qn("a:t"))) for p in ps)
    runs = body.findall(".//" + qn("a:r"))
    props = runs[0].find(qn("a:rPr")) if runs else None
    forbidden = (qn("a:br"), qn("a:fld"), qn("a:hlinkClick"), qn("a:hlinkMouseOver"))
    simple = len(ps) == 1 and len(runs) <= 1 and not any(e.tag in forbidden for e in body.iter())
    if runs:
        simple = simple and len(runs[0].findall(qn("a:t"))) == 1
    para = ps[0].find(qn("a:pPr")) if ps else None
    default = para.find(qn("a:defRPr")) if para is not None else None
    attrs = dict(default.attrib) if default is not None else {}
    if props is not None:
        attrs.update(props.attrib)
    size = float(attrs.get("sz", 0)) / 100
    align = para.get("algn") if para is not None else None
    return dict(
        text=text,
        editable=simple,
        size=size or (30 if is_title else 16),
        bold=attrs["b"] in ("1", "true") if "b" in attrs else is_title,
        align={"ctr": "center", "r": "right"}.get(align, "left"),
        ink=color(props, color(default)),
    )


def geometry(shape):
    try:
        return [round(v.pt, 3) for v in (shape.left, shape.top, shape.width, shape.height)]
    except (ValueError, AttributeError, TypeError):
        return None


def slide_index(slide, ordinal):
    part = str(slide.part.partname).lstrip("/")
    sp_tree = slide._element.cSld
    background = color(sp_tree.find("./" + qn("p:bg") + "/" + qn("p:bgPr")), "#ffffff")
    items = []
    ids = Counter(s.shape_id for s in slide.shapes)
    for s in slide.shapes:
        ident = s.shape_id
        anchor = f"s{slide.slide_id}/n{ident}"
        bounds = geometry(s)
        base = dict(
            name=s.name,
            shape=ident,
            rect=bounds,
            text="",
            editable=False,
            fill=color(s._element.find(qn("p:spPr"))),
            kind="Artwork",
        )
        allowed = ids[ident] == 1 and bool(bounds) and not s.rotation
        if s.has_table and bounds:
            x, y, _, _ = bounds
            for ri, row in enumerate(s.table.rows):
                left = x
                for ci, cell in enumerate(row.cells):
                    w, h = s.table.columns[ci].width.pt, row.height.pt
                    if not cell.is_spanned:
                        item = {**base, **contents(cell._tc.txBody)}
                        item.update(
                            kind="Cell",
                            name=f"{s.name} · R{ri + 1} C{ci + 1}",
                            rect=[left, y, w, h],
                            row=ri,
                            column=ci,
                            fill=color(cell._tc.find(qn("a:tcPr")), "#f3f6f5"),
                        )
                        item["editable"] &= allowed and not cell.is_merge_origin
                        if item["editable"]:
                            item["anchor"] = anchor + f"/r{ri}c{ci}"
                        items.append(item)
                    left += w
                y += row.height.pt
            continue
        if picture_item(s, base, allowed, anchor):
            items.append(base)
            continue
        if s.has_text_frame:
            ph = s._element.find(".//" + qn("p:ph"))
            title = ph is not None and ph.get("type") in ("title", "ctrTitle")
            body = s._element.find(qn("p:txBody"))
            if body is not None:
                base.update(contents(body, title))
                base["kind"] = "Title" if title else "Placeholder" if ph is not None else "Text"
                base["editable"] &= allowed and (
                    s.is_placeholder
                    or s.shape_type == MSO_SHAPE_TYPE.TEXT_BOX
                    or bool(base["text"].strip())
                )
                if base["editable"]:
                    base["anchor"] = anchor
        elif s.has_chart:
            base["kind"] = "Chart"
        items.append(base)
    return dict(part=part, id=slide.slide_id, number=ordinal, items=items, background=background)


def targets(index):
    if "blocks" in index:
        return {i["anchor"]: i for block in index["blocks"] for i in block["items"] if "anchor" in i}
    return {
        item["anchor"]: {**item, "part": slide["part"], "slide": slide["number"]}
        for slide in index["slides"]
        for item in slide["items"]
        if item.get("anchor")
    }


def replace_text(root, target, value):
    shape = next(
        (
            s
            for s in root.find(qn("p:cSld")).find(qn("p:spTree"))
            if s.tag in (qn("p:sp"), qn("p:graphicFrame"))
            and s.find(".//" + qn("p:cNvPr")).get("id") == str(target["shape"])
        ),
        None,
    )
    check(shape is not None, "Destination is no longer present.", 409)
    if "row" in target:
        table = shape.find(".//" + qn("a:tbl"))
        cell = table.findall(qn("a:tr"))[target["row"]].findall(qn("a:tc"))[target["column"]]
        body = cell.find(qn("a:txBody"))
    else:
        body = shape.find(qn("p:txBody"))
    current = contents(body)
    check(
        current["editable"] and current["text"] == target["text"],
        "Destination changed. Reimport the file.",
        409,
    )
    p = body.find(qn("a:p"))
    run = p.find(qn("a:r"))
    if run is None:
        run = etree.Element(qn("a:r"))
        end = p.find(qn("a:endParaRPr"))
        if end is not None:
            from copy import deepcopy

            props = deepcopy(end)
            props.tag = qn("a:rPr")
            run.append(props)
            end.addprevious(run)
        else:
            p.append(run)
        etree.SubElement(run, qn("a:t"))
    run.find(qn("a:t")).text = value


def validate_package(z):
    names = z.namelist()
    check(
        len(names) == len(set(names))
        and len(names) < 5000
        and sum(e.file_size for e in z.infolist()) <= 150_000_000,
        "This package is too large or ambiguous.",
    )
    for entry in names:
        name = entry.lower()
        check(
            not name.startswith("_xmlsignatures/") and not name.endswith("vbaproject.bin"),
            "Use an unsigned, macro-free Office copy.",
        )
        if name.endswith((".xml", ".rels")):
            check(
                b"<!DOCTYPE" not in z.read(entry).replace(b"\0", b"").upper(),
                "Unsupported XML declaration.",
            )


class PowerPoint:
    def inspect(self, raw):
        try:
            with ZipFile(BytesIO(raw)) as z:
                validate_package(z)
            doc = Presentation(BytesIO(raw))
            check(0 < len(doc.slides) <= 250, "Choose a PowerPoint deck with 1–250 slides.")
            index = dict(
                w=doc.slide_width.pt,
                h=doc.slide_height.pt,
                slides=[slide_index(s, i) for i, s in enumerate(doc.slides, 1)],
            )
            check(
                index["w"] > 0
                and index["h"] > 0
                and len({s["id"] for s in index["slides"]}) == len(doc.slides),
                "Invalid slide identifiers or dimensions.",
            )
            return index
        except Problem:
            raise
        except Exception as exc:
            raise Problem("Could not read this presentation. Choose an unencrypted .pptx file.") from exc

    def render(self, raw, index, replacements):
        if not replacements:
            return raw
        by_part = {}
        allowed = targets(index)
        for key, value in replacements.items():
            check(
                key in allowed
                and (
                    isinstance(value, bytes)
                    if allowed[key]["kind"] == "Picture"
                    else isinstance(value, str) and value.isprintable()
                ),
                "Unsupported destination or text.",
            )
            by_part.setdefault(allowed[key]["part"], []).append((allowed[key], value))
        out = BytesIO()
        with ZipFile(BytesIO(raw)) as source, ZipFile(out, "w") as dest:
            dest.comment = source.comment
            changes = patch_parts(source, by_part, replace_text)
            for entry in source.infolist():
                if entry.filename in changes:
                    dest.writestr(entry, changes.pop(entry.filename))
                else:
                    dest.writestr(entry, source.read(entry))
            for name, blob in changes.items():
                dest.writestr(name, blob)
        return out.getvalue()


ADAPTERS: dict[str, DocumentAdapter] = {"pptx": PowerPoint(), "docx": Word()}
