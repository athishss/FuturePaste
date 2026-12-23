"""Patch one picture reference without mutating shared media or other slide shapes."""

import posixpath
from hashlib import sha256
from io import BytesIO

from lxml import etree
from PIL import Image
from pptx.oxml.ns import qn

from .core import check
from .pictures import decode, thumbnail

REL = "http://schemas.openxmlformats.org/package/2006/relationships"
IMAGE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image"
TYPES = "http://schemas.openxmlformats.org/package/2006/content-types"


def picture_item(shape, base, allowed, anchor):
    node = shape._element
    ph = node.find(".//" + qn("p:ph"))
    is_empty = node.tag == qn("p:sp") and ph is not None and ph.get("type") == "pic"
    if node.tag != qn("p:pic") and not is_empty:
        return False
    base["kind"] = "Picture"
    if not is_empty:
        blip = node.find("./" + qn("p:blipFill") + "/" + qn("a:blip"))
        if blip is None or not blip.get(qn("r:embed")) or blip.get(qn("r:link")):
            return True
        try:
            image, _ = decode(shape.image.blob)
            left, top, right, bottom = (
                getattr(shape, "crop_" + edge, 0) for edge in ("left", "top", "right", "bottom")
            )
            if 0 <= left < 1 - right <= 1 and 0 <= top < 1 - bottom <= 1:
                image = image.crop(
                    (
                        round(image.width * left),
                        round(image.height * top),
                        round(image.width * (1 - right)),
                        round(image.height * (1 - bottom)),
                    )
                )
            base["picture"] = thumbnail(image)
            base["imageIdentity"] = sha256(shape.image.blob).hexdigest() + repr((left, top, right, bottom))
        except Exception:
            return True
        # Avoid embedded media, alternate images and non-rectangular masks.
        geom = node.find("./" + qn("p:spPr") + "/" + qn("a:prstGeom"))
        if geom is not None and geom.get("prst") != "rect":
            return True
        if any(
            el.tag.endswith(("videoFile", "audioFile", "svgBlip", "custGeom", "oleObj"))
            for el in node.iter()
            if isinstance(el.tag, str)
        ):
            return True
    if allowed and min(base["rect"][2:]) > 0:
        base.update(editable=True, anchor=anchor)
    return True


def fit_picture(blob, rect):
    """Pad to frame aspect with transparency. Keep the slide shape at its original size."""
    im, _ = decode(blob)
    w, h = rect[2:]
    ratio = w / h
    width = max(im.width, round(im.height * ratio))
    height = max(im.height, round(im.width / ratio))
    scale = min(1, 4096 / max(width, height))
    size = (max(1, round(width * scale)), max(1, round(height * scale)))
    pic = Image.new("RGBA", size)
    im.thumbnail(size, Image.Resampling.LANCZOS)
    pic.paste(im, ((size[0] - im.width) // 2, (size[1] - im.height) // 2))
    buf = BytesIO()
    pic.save(buf, "PNG")
    return buf.getvalue()


def xml(blob):
    return etree.fromstring(blob, etree.XMLParser(resolve_entities=False, no_network=True))


def serialize(root):
    return etree.tostring(root, encoding="UTF-8", xml_declaration=True, standalone=True)


def attach(root, target, rid):
    tree = root.find(qn("p:cSld")).find(qn("p:spTree"))
    shape = next(
        (
            e
            for e in tree
            if e.tag in (qn("p:sp"), qn("p:pic"))
            and e.find(".//" + qn("p:cNvPr")).get("id") == str(target["shape"])
        ),
        None,
    )
    check(shape is not None, "Picture frame no longer exists.", 409)
    if shape.tag == qn("p:sp"):
        # Picture placeholders inherit their geometry from the layout via p:ph.
        ph = shape.find(".//" + qn("p:ph"))
        check(ph is not None and ph.get("type") == "pic", "Expected a picture placeholder.")
        shape.tag = qn("p:pic")
        nv = shape.find(qn("p:nvSpPr"))
        nv.tag = qn("p:nvPicPr")
        props = etree.Element(qn("p:cNvPicPr"))
        etree.SubElement(props, qn("a:picLocks"), noChangeAspect="1")
        nv.replace(nv.find(qn("p:cNvSpPr")), props)
        for child in shape.findall(qn("p:txBody")):
            shape.remove(child)
        fill = etree.Element(qn("p:blipFill"))
        nv.addnext(fill)
    else:
        fill = shape.find(qn("p:blipFill"))
        for child in list(fill):
            fill.remove(child)
    etree.SubElement(fill, qn("a:blip"), {qn("r:embed"): rid})
    etree.SubElement(etree.SubElement(fill, qn("a:stretch")), qn("a:fillRect"))


def patch_parts(source, by_part, replace_text):
    changed = {}
    additions = {}
    names = set(source.namelist())
    for part, edits in by_part.items():
        root = xml(source.read(part))
        folder, name = posixpath.split(part)
        relpath = posixpath.join(folder, "_rels", name + ".rels")
        rels = None
        for target, value in edits:
            if target["kind"] != "Picture":
                replace_text(root, target, value)
                continue
            if rels is None:
                rels = (
                    xml(source.read(relpath))
                    if relpath in names
                    else etree.Element("{" + REL + "}Relationships", nsmap={None: REL})
                )
            used = {e.get("Id") for e in rels}
            n = len(additions) + 1
            while f"fpImage{n}" in used or f"ppt/media/futurepaste{n}.png" in names:
                n += 1
            rid = f"fpImage{n}"
            media = f"ppt/media/futurepaste{n}.png"
            names.add(media)
            additions[media] = fit_picture(value, target["rect"])
            etree.SubElement(
                rels,
                "{" + REL + "}Relationship",
                Id=rid,
                Type=IMAGE,
                Target=posixpath.relpath(media, folder),
            )
            attach(root, target, rid)
        changed[part] = serialize(root)
        if rels is not None:
            changed[relpath] = serialize(rels)
    if additions:
        manifest = "[Content_Types].xml"
        content = xml(source.read(manifest))
        if not any(
            n.get("Extension", "").lower() == "png" and n.get("ContentType") == "image/png" for n in content
        ):
            for media in additions:
                etree.SubElement(
                    content, "{" + TYPES + "}Override", PartName="/" + media, ContentType="image/png"
                )
            changed[manifest] = serialize(content)
    return {**changed, **additions}
