import asyncio
from contextlib import asynccontextmanager, suppress
import logging
from pathlib import Path
from html import escape
from fastapi.responses import HTMLResponse, FileResponse
from .routes import cookie_name
from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from .library import router as library_router
from .progress import router as progress_router
from .quiz import router as quiz_router
from .reading import router as reading_router, sync_book_catalog
from .ai_analysis import router as ai_router
from .routes import accounts
from .practice.routes import router as practice_router
from .practice.admin import router as practice_admin_router
from .practice.maintenance import expire_periodically
from .database import SessionLocal
from .database import get_db
from .service import Problem, current
from sqlalchemy.orm import Session


logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        added = sync_book_catalog()
    except (OSError, ValueError):
        logger.exception("Cannot synchronize the book catalog")
    else:
        if added:
            logger.info("Added %d PDF file(s) to the book catalog", len(added))
    expiry = asyncio.create_task(expire_periodically(SessionLocal)) if get_db not in _app.dependency_overrides else None
    try:
        yield
    finally:
        if expiry:
            expiry.cancel()
            with suppress(asyncio.CancelledError):
                await expiry


app = FastAPI(title="InfoByte ҰБТ", version="1.0", lifespan=lifespan)
app.include_router(accounts)
app.include_router(quiz_router)
app.include_router(library_router)
app.include_router(progress_router)
app.include_router(reading_router)
app.include_router(ai_router)
app.include_router(practice_router)
app.include_router(practice_admin_router)
frontend = Path(__file__).resolve().parents[2] / "Frontend"
app.mount("/practice", StaticFiles(directory=frontend / "practice", html=True), name="practice")
monaco = frontend / "node_modules" / "monaco-editor" / "min" / "vs"
runtime = frontend / "node_modules" / "pyodide"
@app.get("/practice-runtime/{asset}", include_in_schema=False)
def practice_runtime(asset: str):
    files = {"pyodide.js", "pyodide.asm.js", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json"}
    if asset not in files or not (runtime / asset).is_file():
        return JSONResponse({"detail": "Pyodide файлы табылмады."}, status_code=404)
    return FileResponse(runtime / asset)

if monaco.is_dir():
    app.mount("/practice-editor/vs", StaticFiles(directory=monaco), name="practice-editor")



@app.exception_handler(Problem)
async def domain_error(request: Request, error: Problem):
    return JSONResponse({"detail": error.message}, status_code=error.status)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, error: RequestValidationError):
    fields = [{"field": ".".join(map(str, e["loc"])), "message": e["msg"]} for e in error.errors()]
    return JSONResponse({"detail": "Енгізілген деректерді тексеріңіз.", "errors": fields}, status_code=422)


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(frontend / "index.html")


@app.get("/welcome.html", include_in_schema=False)
def welcome(request: Request, db: Session = Depends(get_db)):
    try:
        user = current(db, request.cookies.get(cookie_name, ""))
    except Problem:
        return RedirectResponse("/infobyte-auth/login.html", status_code=303)
    page = frontend / "welcome.html"
    if not page.is_file():
        return HTMLResponse("welcome.html файлын main/Frontend ішіне орналастырыңыз.", status_code=503)
    content = page.read_text(encoding="utf-8-sig").replace("{{full_name}}", escape(user.full_name))
    return HTMLResponse(content, headers={"Cache-Control": "no-store"})


app.mount("/infobyte-auth", StaticFiles(directory=frontend / "infobyte-auth"), name="frontend")




app.mount("/shared", StaticFiles(directory=frontend / "shared"), name="shared")

@app.get("/{filename}", include_in_schema=False)
def home_asset(filename: str):
    if filename in {
        "main.css",
        "main.js",
        "logo.jpg",
        "index.html",
        "welcome.css",
        "welcome.js",
        "tests.css",
        "welcome.html",
        "infobyte-auth/login.html",
        "infobyte-auth/register.html",
        "infobyte-auth/main.css",
        "infobyte-auth/main.js",
        "infobyte-auth/logo.jpg",
        "library.html", "tests.html", "mistakes.html", "mistakes.css",
        "reading.html", "reading.css", "reading.js",
        "progress.html", "progress.css", "progress.js"}:
        headers = {"Cache-Control": "no-store"} if filename == "tests.html" else None
        return FileResponse(frontend / filename, headers=headers)
    return JSONResponse({"detail": "Файл табылмады."}, status_code=404)
