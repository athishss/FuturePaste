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
from .locations import Locations
from .picture_parts import patch_parts, picture_item
from .word import Word


class DocumentAdapter(Protocol):
    def targets(self, index: dict) -> dict: ...
    def label(self, item: dict) -> str: ...
    def identity(self, item: dict) -> tuple | None: ...
    def preview(self, item: dict, value: str | dict) -> dict: ...
    def signature(self, item: dict, text=None) -> str: ...
    def remap(self, current, incoming, active_sig, original_sig, incoming_sig, unchanged) -> dict: ...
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


def lines(body):
    """Keep paragraph and soft break boundaries so edits cannot consume neighbouring bullets."""
    for p in body.findall(qn("a:p")):
        group = []
        for node in p:
            if node.tag == qn("a:br"):
                yield p, group, node
                group = []
            elif node.tag not in (qn("a:pPr"), qn("a:endParaRPr")):
                group.append(node)
        yield p, group, p.find(qn("a:endParaRPr"))


def visible_style(props):
    if props is None:
        return b""
    # PowerPoint can split a run solely to record spelling/proofing state.
    attrs = tuple(sorted((k, v) for k, v in props.attrib.items() if k not in {"dirty", "err", "smtClean"}))
    children = tuple(etree.tostring(ch, with_tail=False) for ch in props)
    return (attrs, children) if attrs or children else b""


def line_content(line, is_title=False):
    p, elements, _ = line
    text = "".join(t.text or "" for e in elements for t in e.iter(qn("a:t")))
    runs = [e for e in elements if e.tag == qn("a:r")]
    props = runs[0].find(qn("a:rPr")) if runs else None
    forbidden = (qn("a:hlinkClick"), qn("a:hlinkMouseOver"))
    styles = [r.find(qn("a:rPr")) for r in runs]
    simple = (
        len(runs) == len(elements)
        and all(len(r.findall(qn("a:t"))) == 1 for r in runs)
        and not any(e.tag in forbidden for e in p.iter())
        and len({visible_style(s) for s in styles}) <= 1
    )
    para = p.find(qn("a:pPr"))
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


def add_lines(items, base, body, anchor, allowed, title=False, allow_empty=True):
    rows = list(lines(body))
    if not rows:
        items.append(base)
        return
    for i, row in enumerate(rows):
        item = {**base, **line_content(row, title)}
        marker = row[0].find(qn("a:pPr") + "/" + qn("a:buChar"))
        if marker is not None and (not i or rows[i - 1][0] is not row[0]):
            item["bullet"] = marker.get("char", "")[:1]
        item["editable"] &= allowed and (allow_empty or bool(item["text"].strip()))
        local = anchor
        if len(rows) > 1:
            local += f"/line{i}"
            item.update(line=i, name=f"{base['name']} · Line {i + 1}")
            if base["rect"]:
                x, y, w, h = base["rect"]
                item["rect"] = [x, y + i * h / len(rows), w, h / len(rows)]
        if item["editable"]:
            item["anchor"] = local
        items.append(item)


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
                        item = base.copy()
                        item.update(
                            kind="Cell",
                            name=f"{s.name} · R{ri + 1} C{ci + 1}",
                            rect=[left, y, w, h],
                            row=ri,
                            column=ci,
                            fill=color(cell._tc.find(qn("a:tcPr")), "#f3f6f5"),
                        )
                        add_lines(
                            items,
                            item,
                            cell._tc.txBody,
                            anchor + f"/r{ri}c{ci}",
                            allowed and not cell.is_merge_origin,
                        )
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
                base["kind"] = "Title" if title else "Placeholder" if ph is not None else "Text"
                add_lines(
                    items,
                    base,
                    body,
                    anchor,
                    allowed,
                    title,
                    s.is_placeholder or s.shape_type == MSO_SHAPE_TYPE.TEXT_BOX,
                )
                continue
        elif s.has_chart:
            base["kind"] = "Chart"
        items.append(base)
    return dict(part=part, id=slide.slide_id, number=ordinal, items=items, background=background)


def targets(index):
    # Earlier saved indexes predate the adapter field.
    return ADAPTERS[index.get("adapter", "docx" if "blocks" in index else "pptx")].targets(index)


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
    rows = list(lines(body))
    index = target.get("line", 0)
    check(index < len(rows) and ("line" in target or len(rows) == 1), "Line changed.", 409)
    current = line_content(rows[index])
    check(
        current["editable"] and current["text"] == target["text"],
        "Destination changed. Reimport the file.",
        409,
    )
    p, runs, end = rows[index]
    if runs:
        run = runs[0]
        for redundant in runs[1:]:
            redundant.find(qn("a:t")).text = ""
    else:
        run = etree.Element(qn("a:r"))
        if end is not None:
            from copy import deepcopy

            if end.tag == qn("a:endParaRPr"):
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


class PowerPoint(Locations):
    def label(self, item):
        return f"Slide {item['slide']} \u00b7 {item['name']}"

    def identity(self, item):
        if item.get("shape") and "row" not in item and "line" not in item:
            return "shape", item["anchor"]
        return None

    def targets(self, index):
        return {
            item["anchor"]: {**item, "part": slide["part"], "slide": slide["number"]}
            for slide in index["slides"]
            for item in slide["items"]
            if item.get("anchor")
        }

    def inspect(self, raw):
        try:
            with ZipFile(BytesIO(raw)) as z:
                validate_package(z)
            doc = Presentation(BytesIO(raw))
            # python-pptx renumbers ZIP parts on first access to doc.slides.
            # We patch the original ZIP, so walk its relationships directly.
            ids = doc.part._element.get_or_add_sldIdLst()
            check(0 < len(ids) <= 250, "Choose a PowerPoint deck with 1–250 slides.")
            index = dict(
                adapter="pptx",
                originalParts=True,
                w=doc.slide_width.pt,
                h=doc.slide_height.pt,
                slides=[slide_index(doc.part.related_slide(s.rId), i) for i, s in enumerate(ids, 1)],
            )
            check(
                index["w"] > 0
                and index["h"] > 0
                and len({s["id"] for s in index["slides"]}) == len(ids)
                and len({s["part"] for s in index["slides"]}) == len(ids),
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
        if not index.get("originalParts"):
            # Legacy workspaces retain stable slide/shape IDs but their part
            # names can describe display order. Recover from the original.
            index = self.inspect(raw)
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
