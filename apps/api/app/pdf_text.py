"""Page-aware PDF extraction. Run in a short-lived child process for web requests."""
import json
import logging
import sys
from io import BytesIO

from pypdf import PdfReader


class InvalidPDF(Exception):
    pass


class TooLarge(Exception):
    pass


def extract(data: bytes) -> list[dict]:
    if len(data) > 5 * 1024 * 1024:
        raise TooLarge()
    if not data.startswith(b"%PDF-"):
        raise InvalidPDF()
    chunks = []
    total = 0
    try:
        pdf = PdfReader(BytesIO(data))
        if pdf.is_encrypted:
            raise InvalidPDF()
        if len(pdf.pages) > 20:
            raise TooLarge()
        for number, page in enumerate(pdf.pages, 1):
            raw = page.extract_text() or ""
            total += len(raw)
            if total > 40_000:
                raise TooLarge()
            text = " ".join(raw.replace("\x00", " ").split())
            start = 0
            while start < len(text):
                end = min(start + 1800, len(text))
                if end < len(text):
                    boundary = text.rfind(" ", end - 200, end)
                    if boundary > start:
                        end = boundary
                chunks.append({"page": number, "content": text[start:end].strip()})
                if end == len(text):
                    break
                start = end - 270
    except TooLarge:
        raise
    except Exception:
        raise InvalidPDF() from None
    if not chunks:
        raise InvalidPDF()
    return chunks


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    try:
        print(json.dumps(extract(sys.stdin.buffer.read())))
    except TooLarge:
        sys.exit(2)
    except InvalidPDF:
        sys.exit(3)
