import logging

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response
from pydantic import BaseModel

from .pdf_access import BOOKS, page_png, pdf_path, pdf_version
from .pdf_search import clean, search_collection
from .reading import book_catalog
from .routes import current_user


class Passage(BaseModel):
    book: str
    book_id: str
    version: str
    page: int
    page_count: int
    before: str
    match: str
    after: str
    rects: list[tuple[float, float, float, float]]


class SearchResult(BaseModel):
    results: list[Passage]
    notice: str


router = APIRouter(prefix="/api/books", dependencies=[Depends(current_user)])


@router.get("/search", response_model=SearchResult)
def search_books(q: str = Query(min_length=1, max_length=120)):
    if not clean(q):
        raise HTTPException(422, "Термин енгізіңіз.")
    titles = {book["file"]: book["title"] for book in book_catalog()}
    data = search_collection(BOOKS, q)
    for result in data["results"]:
        result["book"] = titles.get(result["book_id"], result["book"])
    return data


@router.get("/{book_id}/pages/{page}", response_class=Response)
def view_page(book_id: str, page: int = Path(ge=1), version: str = Query(min_length=1)):
    path = pdf_path(book_id)
    if path is None:
        raise HTTPException(404, "Бұл кітаптың PDF файлы табылмады.")
    try:
        if pdf_version(path.stat()) != version:
            raise HTTPException(409, "Кітап жаңартылды. Терминді қайта іздеңіз.")
        image = page_png(path, version, page)
    except IndexError as error:
        raise HTTPException(404, "Кітапта мұндай бет жоқ.") from error
    except HTTPException:
        raise
    except Exception as error:
        logging.getLogger(__name__).exception("Cannot render %s page %d", book_id, page)
        raise HTTPException(503, "PDF бетін оқу мүмкін болмады.") from error
    return Response(image, media_type="image/png", headers={"Cache-Control": "private, no-store"})
