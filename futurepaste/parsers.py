"""Local, schema-free text extraction. No network or model access."""

import csv
import json
from io import BytesIO, StringIO

from pypdf import PdfReader

SUFFIXES = {".txt", ".md", ".markdown", ".csv", ".json", ".pdf"}
MAX_BYTES = 8_000_000
MAX_TEXT = 250_000


def parse(suffix, data):
    if suffix == ".pdf":
        doc = PdfReader(BytesIO(data))
        if doc.is_encrypted or len(doc.pages) > 100:
            raise ValueError("Use an unencrypted PDF of up to 100 pages.")
        result = "\n\n".join((page.extract_text() or "").strip() for page in doc.pages)
    else:
        result = data.decode("utf-8-sig")
        if suffix == ".json":
            result = json.dumps(json.loads(result), ensure_ascii=False, indent=2)
        elif suffix == ".csv":
            reader = csv.reader(StringIO(result, newline=""), strict=True)
            rows = [" | ".join(row) for row in reader]
            result = "\n".join(rows)
    if not result.strip() or len(result) > MAX_TEXT or "\0" in result:
        raise ValueError("Missing or overly large text.")
    return result.strip()
