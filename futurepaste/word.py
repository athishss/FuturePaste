"""WordprocessingML adapter for whole, simple main-body paragraphs and unmerged table cells."""

from io import BytesIO
from zipfile import ZipFile

from lxml import etree

from .core import Problem, check
from .locations import Locations

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
PART = "word/document.xml"
SPACE = "{http://www.w3.org/XML/1998/namespace}space"


def parse(data):
    root = etree.fromstring(data, etree.XMLParser(resolve_entities=False, no_network=True))
    check(root.tag == W + "document" and root.find(W + "body") is not None, "Unsupported Word document.")
    return root


def paragraph(p, name, anchor, *, cell=False):
    runs = p.findall(W + "r")
    text = "".join(t.text or "" for t in p.iter(W + "t"))
    style = p.find(W + "pPr/" + W + "pStyle")
    style = style.get(W + "val", "") if style is not None else ""
    heading = style.lower().startswith(("heading", "title"))
    marks = {W + "bookmarkStart", W + "bookmarkEnd", W + "proofErr"}
    styles = [r.find(W + "rPr") for r in runs]
    between = list(p)[p.index(runs[0]) + 1 : p.index(runs[-1])] if len(runs) > 1 else []
    simple = (
        anchor is not None
        and len({etree.tostring(s, with_tail=False) if s is not None else None for s in styles}) <= 1
        and all(child.tag in (W + "r", W + "proofErr") for child in between)
        and all(child.tag in (W + "pPr", W + "r") or child.tag in marks for child in p)
        and not any(
            child.tag in (W + "pPrChange", W + "rPrChange", W + "vanish", W + "del", W + "ins")
            for child in p.iter()
        )
    )
    for run in runs:
        simple = (
            simple
            and len(run.findall(W + "t")) <= 1
            and all(child.tag in (W + "rPr", W + "t") for child in run)
        )
    return dict(
        name=name,
        kind="Cell" if cell else "Heading" if heading else "Paragraph",
        style=style,
        paragraphId=p.get("{http://schemas.microsoft.com/office/word/2010/wordml}paraId"),
        text=text,
        editable=simple,
        **({"anchor": anchor} if simple else {}),
    )


def index_body(root):
    """Positions refer to the immutable original XML. Never treat a field result as editable."""
    blocks = []
    nodes = {}
    count = 0
    tables = 0
    depth = 0

    def inside_field(node):
        nonlocal depth
        guarded = bool(depth)
        for field in node.iter(W + "fldChar"):
            guarded = True
            typ = field.get(W + "fldCharType")
            if typ == "begin":
                depth += 1
            elif typ == "end":
                depth = max(0, depth - 1)
        return guarded

    for pos, node in enumerate(root.find(W + "body")):
        if node.tag == W + "p":
            count += 1
            key = f"b{pos}"
            item = paragraph(node, f"Paragraph {count}", None if inside_field(node) else key)
            blocks.append(dict(kind="paragraph", items=[item]))
            if item["editable"]:
                nodes[key] = node
        elif node.tag == W + "tbl":
            tables += 1
            rows = []
            items = []
            for r, row in enumerate(node.findall(W + "tr")):
                line = []
                for c, cell in enumerate(row.findall(W + "tc")):
                    key = f"b{pos}/r{r}c{c}"
                    ps = cell.findall(W + "p")
                    locked = inside_field(cell)
                    simple = (
                        not locked
                        and len(ps) == 1
                        and all(ch.tag in (W + "tcPr", W + "p") for ch in cell)
                        and not any(
                            cell.find(W + "tcPr/" + W + prop) is not None
                            for prop in ("gridSpan", "vMerge", "hMerge")
                        )
                    )
                    label = f"Table {tables} · R{r + 1} C{c + 1}"
                    if simple:
                        item = paragraph(ps[0], label, key, cell=True)
                        if item["editable"]:
                            nodes[key] = ps[0]
                    else:
                        item = dict(
                            name=label,
                            kind="Cell",
                            text=" ".join(x.text or "" for x in cell.iter(W + "t")),
                            editable=False,
                        )
                    line.append(len(items))
                    items.append(item)
                rows.append(line)
            blocks.append(dict(kind="table", items=items, rows=rows))
        elif node.tag != W + "sectPr":
            inside_field(node)
            blocks.append(dict(kind="other", items=[]))
    check(
        0 < len(blocks) <= 3000 and sum(len(b["items"]) for b in blocks) <= 10000,
        "Use a Word document with up to 3,000 blocks and 10,000 elements.",
    )
    return dict(blocks=blocks, part=PART), nodes


class Word(Locations):
    def label(self, item):
        return item["name"]

    def identity(self, item):
        return ("paragraph", item["paragraphId"]) if item.get("paragraphId") else None

    def targets(self, index):
        return {i["anchor"]: i for block in index["blocks"] for i in block["items"] if "anchor" in i}

    def inspect(self, raw):
        from .documents import validate_package

        try:
            with ZipFile(BytesIO(raw)) as package:
                validate_package(package)
                types = etree.fromstring(
                    package.read("[Content_Types].xml"),
                    etree.XMLParser(resolve_entities=False, no_network=True),
                )
                check(
                    any(
                        t.get("PartName") == "/" + PART
                        and t.get("ContentType")
                        == "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
                        for t in types
                    ),
                    "Choose a standard macro-free .docx file.",
                )
                if "word/settings.xml" in package.namelist():
                    settings = etree.fromstring(
                        package.read("word/settings.xml"),
                        etree.XMLParser(resolve_entities=False, no_network=True),
                    )
                    protection = settings.find(W + "documentProtection")
                    check(
                        protection is None or protection.get(W + "enforcement") in ("0", "false", "off"),
                        "This Word file has editing restrictions.",
                    )
                return index_body(parse(package.read(PART)))[0]
        except Problem:
            raise
        except Exception as exc:
            raise Problem("Could not read this Word document. Choose an unencrypted .docx file.") from exc

    def render(self, raw, index, replacements):
        if not replacements:
            return raw
        out = BytesIO()
        with ZipFile(BytesIO(raw)) as source, ZipFile(out, "w") as dest:
            root = parse(source.read(PART))
            actual, nodes = index_body(root)
            check(actual == index, "Word structure has changed. Review again.", 409)
            for key, value in replacements.items():
                check(
                    key in nodes and isinstance(value, str) and value.isprintable(),
                    "Unsupported Word destination or text.",
                )
                p = nodes[key]
                run = p.find(W + "r")
                if run is None:
                    run = etree.SubElement(p, W + "r")
                    end = p.find(W + "bookmarkEnd")
                    if end is not None:
                        end.addprevious(run)
                for extra in p.findall(W + "r")[1:]:
                    tail = extra.find(W + "t")
                    if tail is not None:
                        tail.text = ""
                t = run.find(W + "t")
                if t is None:
                    t = etree.SubElement(run, W + "t")
                t.text = value
                if value != value.strip():
                    t.set(SPACE, "preserve")
            dest.comment = source.comment
            for part in source.infolist():
                data = (
                    etree.tostring(root, encoding="UTF-8", xml_declaration=True, standalone=True)
                    if part.filename == PART
                    else source.read(part)
                )
                dest.writestr(part, data)
        return out.getvalue()
