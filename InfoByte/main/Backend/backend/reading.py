"""Catalog and on-demand PDF delivery for the reading section."""
import hashlib
import json
import re
from pathlib import Path
from tempfile import NamedTemporaryFile

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, Response

from .routes import current_user
from .pdf_access import BOOKS, pdf_path, safe_pdf_name

CATALOG = BOOKS / "catalog.json"

router = APIRouter(
    prefix="/api/reading",
    tags=["Reading"],
    dependencies=[Depends(current_user)],
)


def _automatic_book_id(filename, used_ids):
    """Build a stable id without depending on optional PDF metadata."""
    stem = Path(filename).stem.casefold()
    slug = re.sub(r"[^\w]+", "-", stem, flags=re.UNICODE).replace("_", "-").strip("-")
    if not slug:
        slug = hashlib.sha256(filename.encode("utf-8")).hexdigest()[:12]
    base = f"auto-{slug}"
    candidate = base
    number = 2
    folded_ids = {value.casefold() for value in used_ids}
    while candidate.casefold() in folded_ids:
        candidate = f"{base}-{number}"
        number += 1
    return candidate


def _automatic_title(filename):
    title = re.sub(r"[_-]+", " ", Path(filename).stem).strip()
    return title or filename


def sync_book_catalog(books_dir=BOOKS, catalog_path=CATALOG):
    """Persist catalog entries for PDF files that have not been registered yet.

    Existing entries are intentionally left untouched so their curated metadata
    always wins. The replacement is atomic, preventing a partially written JSON
    file if startup is interrupted.
    """
    books_dir = Path(books_dir)
    catalog_path = Path(catalog_path)
    books_dir.mkdir(parents=True, exist_ok=True)

    try:
        entries = json.loads(catalog_path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        entries = []
    if not isinstance(entries, list):
        raise ValueError("Book catalog must contain a JSON list.")

    registered_files = {
        entry["file"].casefold()
        for entry in entries
        if isinstance(entry, dict) and safe_pdf_name(entry.get("file"))
    }
    used_ids = {
        entry["id"]
        for entry in entries
        if isinstance(entry, dict) and isinstance(entry.get("id"), str) and entry["id"].strip()
    }
    pdf_files = sorted(
        (
            path
            for path in books_dir.iterdir()
            if path.suffix.casefold() == ".pdf" and path.is_file() and not path.is_symlink()
        ),
        key=lambda path: path.name.casefold(),
    )

    added = []
    for path in pdf_files:
        if path.name.casefold() in registered_files:
            continue
        book_id = _automatic_book_id(path.name, used_ids)
        entry = {
            "id": book_id,
            "title": _automatic_title(path.name),
            "file": path.name,
        }
        entries.append(entry)
        added.append(entry)
        registered_files.add(path.name.casefold())
        used_ids.add(book_id)

    if not added:
        return []

    catalog_path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(
        "w", encoding="utf-8", dir=catalog_path.parent, delete=False, newline="\n"
    ) as scratch:
        temporary = Path(scratch.name)
        json.dump(entries, scratch, ensure_ascii=False, indent=2)
        scratch.write("\n")
    try:
        temporary.replace(catalog_path)
    finally:
        temporary.unlink(missing_ok=True)
    return added


def book_catalog():
    try:
        entries = json.loads(CATALOG.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except (OSError, json.JSONDecodeError) as error:
        raise HTTPException(500, "Кітап каталогын оқу мүмкін болмады.") from error

    if not isinstance(entries, list):
        raise HTTPException(500, "Кітап каталогының пішімі дұрыс емес.")

    books = []
    seen_ids = set()
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        book_id = entry.get("id")
        title = entry.get("title")
        if (
            not isinstance(book_id, str)
            or not book_id.strip()
            or book_id in seen_ids
            or not isinstance(title, str)
            or not title.strip()
            or not safe_pdf_name(entry.get("file"))
        ):
            continue
        seen_ids.add(book_id)
        book = {
            key: entry.get(key)
            for key in ("id", "title", "subject", "grade", "publisher", "year", "authors", "file")
        }
        authors = book.get("authors")
        book["authors"] = [name for name in authors if isinstance(name, str) and name.strip()] if isinstance(authors, list) else []
        book["available"] = pdf_path(book["file"]) is not None
        books.append(book)
    return books


def _find_book(book_id):
    for book in book_catalog():
        if book["id"] == book_id:
            return book
    raise HTTPException(404, "Кітап табылмады.")


def _require_pdf(book):
    path = pdf_path(book.get("file"))
    if path is None:
        raise HTTPException(404, "Бұл кітаптың PDF файлы табылмады.")
    return path


@router.get("/books")
def list_books():
    """Return metadata only; PDF bytes are read on an explicit request."""
    return book_catalog()


@router.head("/books/{book_id}/pdf")
def check_pdf(book_id: str):
    path = _require_pdf(_find_book(book_id))
    return Response(
        status_code=200,
        headers={
            "Content-Type": "application/pdf",
            "Content-Length": str(path.stat().st_size),
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/books/{book_id}/pdf")
def get_pdf(book_id: str):
    path = _require_pdf(_find_book(book_id))
    return FileResponse(
        path,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{path.name}"',
            "Cache-Control": "private, no-store",
        },
    )
