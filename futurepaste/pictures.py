"""Local picture decoding, metadata removal, previews and optional Windows text recognition."""

import base64
import os
import subprocess
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps

SUFFIXES = {".png", ".jpg", ".jpeg"}


@dataclass(frozen=True)
class Picture:
    data: bytes
    preview: str
    text: str
    method: str


def windows_text(data):
    if os.name != "nt":
        return ""
    executable = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    script = Path(__file__).with_name("ocr.ps1").read_text(encoding="utf8")
    try:
        # Fixed script, no filename, caption or other untrusted data in its arguments.
        result = subprocess.run(
            [
                str(executable),
                "-NoProfile",
                "-NonInteractive",
                "-EncodedCommand",
                base64.b64encode(script.encode("utf-16le")).decode("ascii"),
            ],
            input=data,
            capture_output=True,
            check=True,
            timeout=12,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        return result.stdout.decode("utf8").strip()[:3000]
    except (OSError, UnicodeError, subprocess.SubprocessError):
        return ""


def decode(data):
    with Image.open(BytesIO(data), formats=["JPEG", "PNG"]) as im:
        if im.width * im.height > 16_000_000 or getattr(im, "n_frames", 1) != 1:
            raise ValueError("Use a still image up to 16 megapixels.")
        im.load()
        # Do not collect location, camera identity, software or author fields.
        description = im.info.get("Description") or im.getexif().get(270) or im.info.get("Title")
        description = description.strip()[:3000] if isinstance(description, str) else ""
        picture = ImageOps.exif_transpose(im).convert(
            "RGBA" if "A" in im.getbands() or "transparency" in im.info else "RGB"
        )
        picture.info.clear()
        return picture, description


def thumbnail(image):
    smaller = image.copy()
    smaller.thumbnail((720, 480), Image.Resampling.LANCZOS)
    buf = BytesIO()
    smaller.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def read_picture(data):
    image, caption = decode(data)
    clean = BytesIO()
    if image.mode == "RGB" and data.startswith(b"\xff\xd8"):
        image.save(clean, format="JPEG", quality=95)
    else:
        image.save(clean, format="PNG")
    raw = clean.getvalue()
    if len(raw) > 16_000_000:
        raise ValueError("Decoded image too large.")
    method = "Embedded description" if caption else "Windows OCR"
    if not caption:
        sample = image.copy()
        sample.thumbnail((3000, 3000), Image.Resampling.LANCZOS)
        buf = BytesIO()
        sample.save(buf, format="PNG")
        caption = windows_text(buf.getvalue())
    return Picture(raw, thumbnail(image), caption, method if caption else "Needs a description")
