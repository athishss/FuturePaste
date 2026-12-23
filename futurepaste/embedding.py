"""Embed the two bundled DM Sans faces in a python-pptx presentation."""

import struct
from functools import lru_cache
from io import BytesIO

from fontTools.ttLib import TTFont
from pptx.opc.constants import RELATIONSHIP_TYPE
from pptx.opc.package import Part
from pptx.opc.packuri import PackURI
from pptx.oxml.ns import qn
from pptx.oxml.xmlchemy import OxmlElement


@lru_cache(maxsize=2)
def eot(path):
    # Uncompressed Embedded OpenType 0x00020001, https://www.w3.org/submissions/EOT/#Version2
    ttf = path.read_bytes()
    font = TTFont(BytesIO(ttf))
    os2 = font["OS/2"]
    if os2.fsType != 0:
        raise ValueError("Expected unrestricted embedding for the bundled fonts.")
    names = bytearray()
    for name_id in (1, 2, 5, 4):
        name = font["name"].getDebugName(name_id).encode("utf-16le")
        names += struct.pack("<HH", 0, len(name)) + name
    names += bytes(4)  # Empty root string.
    header = struct.Struct("<4I10sBBIHH7I16x")
    return (
        header.pack(
            header.size + len(names) + len(ttf),
            len(ttf),
            0x20001,
            0,
            font.getTableData("OS/2")[32:42],
            1,
            os2.fsSelection & 1,
            os2.usWeightClass,
            os2.fsType,
            0x504C,
            os2.ulUnicodeRange1,
            os2.ulUnicodeRange2,
            os2.ulUnicodeRange3,
            os2.ulUnicodeRange4,
            os2.ulCodePageRange1,
            os2.ulCodePageRange2,
            font["head"].checkSumAdjustment,
        )
        + names
        + ttf
    )


def embed_fonts(doc, folder):
    root = doc._element
    root.set("embedTrueTypeFonts", "1")
    root.set("saveSubsetFonts", "0")
    fonts = OxmlElement("p:embeddedFontLst")
    root.find(qn("p:notesSz")).addnext(fonts)
    family = OxmlElement("p:embeddedFont")
    fonts.append(family)
    description = OxmlElement("p:font")
    description.attrib.update({"typeface": "DM Sans", "pitchFamily": "2", "charset": "0"})
    family.append(description)
    for i, face in enumerate(("regular", "bold"), 1):
        part = Part(
            PackURI(f"/ppt/fonts/font{i}.fntdata"),
            "application/x-fontdata",
            doc.part.package,
            eot(folder / f"DMSans-{face.capitalize()}.ttf"),
        )
        rid = doc.part.relate_to(part, RELATIONSHIP_TYPE.FONT)
        child = OxmlElement(f"p:{face}")
        child.set(qn("r:id"), rid)
        family.append(child)
