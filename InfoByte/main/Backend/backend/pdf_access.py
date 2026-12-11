"""Shared paths, file identities and rendering for the local PDF library."""
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from threading import RLock

import pypdfium2 as pdfium


BOOKS = Path(__file__).resolve().parents[2] / "Frontend" / "books"
# FastAPI runs synchronous handlers on worker threads. PDFium requires serial access.
PDFIUM_LOCK = RLock()


def safe_pdf_name(value):
    return (
        isinstance(value, str)
        and bool(value.strip())
        and value == Path(value).name
        and "/" not in value
        and "\\" not in value
        and Path(value).suffix.lower() == ".pdf"
    )


def pdf_path(filename):
    if not safe_pdf_name(filename):
        return None
    candidate = BOOKS / filename
    try:
        if candidate.is_symlink() or not candidate.is_file():
            return None
        resolved = candidate.resolve(strict=True)
        return resolved if resolved.parent == BOOKS.resolve(strict=True) else None
    except OSError:
        return None


def pdf_version(stat):
    return f"{stat.st_mtime_ns:x}-{stat.st_size:x}"


@lru_cache(maxsize=8)
def page_png(path, version, number):
    """Render the same visible page area used by the search coordinates."""
    with PDFIUM_LOCK, pdfium.PdfDocument(path) as document:
        if not 1 <= number <= len(document):
            raise IndexError(number)
        page = document[number - 1]
        scale = 1600 / max(page.get_size())
        bitmap = page.render(scale=scale)
        try:
            output = BytesIO()
            with bitmap.to_pil() as image:
                image.save(output, format="PNG")
            return output.getvalue()
        finally:
            bitmap.close()
