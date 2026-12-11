"""Search complete textbook sentences, preserving their PDF word coordinates."""
import gzip
import hashlib
import json
import logging
import re
from dataclasses import dataclass
from collections import Counter
from pathlib import Path
from threading import Lock
from unicodedata import normalize

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c

from .pdf_access import PDFIUM_LOCK, pdf_version


INDEXES = Path(__file__).resolve().parents[1] / "book_indexes"
_books = {}
_cache_lock = Lock()
END = re.compile(r'[.!?…]+[»”")\]]*(?=\s|$)')
LEADER = re.compile(r'^(?:[^\w«"(]+|\d+[.)]\s+)+')


def clean(text):
    return " ".join(normalize("NFC", text).split())


@dataclass
class Sentence:
    text: str
    # Sentence offsets, physical PDF page and normalized word box.
    words: list


def sentences(lines):
    text = ""
    words = []
    for page, line in lines:
        for i, (token, x0, y0, x1, y1) in enumerate(line):
            token = clean(token)
            if not token:
                continue
            if (i == 0 and text.endswith(("-", "\u00ad")) and len(text) > 1
                    and text[-2].isalpha() and token[0].islower()):
                text = text[:-1]
                start, end, old_page, box = words[-1]
                words[-1] = (start, end - 1, old_page, box)
            elif text:
                text += " "
            start = len(text)
            text += token
            words.append((start, len(text), page, (x0, y0, x1, y1)))

    start = 0
    for stop in END.finditer(text):
        end = stop.end()
        fragment = text[start:end]
        # Keep initials and short abbreviations with their following words.
        if (stop.group() == "." and end < len(text) and
                re.search(r"(?:\b[А-ЯӘҒҚҢӨҰҮҺІA-Z]|\bт\.[бс]|\bмыс|\bт\.с\.с)$",
                          text[:stop.start()])):
            continue
        leader = LEADER.match(fragment)
        offset = start + (leader.end() if leader else 0)
        value = text[offset:end]
        # A period on the next list number/bullet is not a sentence terminator.
        list_fragment = re.search(r";\s*(?:\d+\s*)?\.$", value)
        if not list_fragment and re.search(r"[^\W\d_]{2}", value):
            spans = [(max(a - offset, 0), min(b, end) - offset, page, box)
                     for a, b, page, box in words if a < end and b > offset]
            yield Sentence(value, spans)
        start = end


def line_text(line):
    return " ".join(word[0] for word in line)


def page_paragraphs(page, headers):
    """Merge OCR blocks when a printed sentence continues in the next block."""
    paragraph = []
    for lines in page:
        if not lines:
            continue
        if lines[0][0][2] < 1200 and line_text(lines[0]) in headers:
            lines = lines[1:]
            if not lines:
                continue
        if paragraph:
            previous = paragraph[-1][-1]
            following = lines[0][0]
            # Tesseract sometimes puts the end of a wrapped paragraph in a new block.
            # Restrict the join to the same column and adjacent baselines.
            joins = (following[0][0].islower() and not re.search(r'[.!?…:][»”")]*$', previous[0])
                     and -30 <= following[2] - previous[4] <= 220
                     and abs(lines[0][0][1] - paragraph[-1][0][1]) < 800)
            if not joins:
                yield paragraph
                paragraph = []
        paragraph.extend(lines)
    if paragraph:
        yield paragraph


def book_sentences(raw_pages, headers):
    """Join a wrapped paragraph at a page break while retaining every word's page."""
    groups = []
    previous_bottom = None
    for number, page in enumerate(raw_pages, 1):
        heading = line_text(page[0][0]).casefold() if page and page[0] else ""
        if heading in {"пайдаланған әдебиеттер", "пайдаланылған әдебиеттер", "мазмұны"}:
            previous_bottom = None
            continue
        paragraphs = [[(number, line) for line in lines] for lines in page_paragraphs(page, headers)]
        # OCR may visit a figure after the body text. Use the physical top and
        # bottom of the body, ignoring standalone folios.
        body = [p for p in paragraphs if any(re.search(r"[^\W\d_]", w[0]) for _, line in p for w in line)]
        if not body:
            previous_bottom = None
            continue
        top = min(body, key=lambda p: p[0][1][0][2])
        bottom = max(body, key=lambda p: p[-1][1][0][2])
        first = top[0][1][0]
        if previous_bottom and first[2] < 1600 and first[0][0].islower():
            last = previous_bottom[-1][1][-1]
            if (7600 < last[2] < 9400 and (last[0][-1].isalpha() or last[0].endswith("-"))
                    and abs(previous_bottom[-1][1][0][1] - first[1]) < 1500):
                paragraphs.remove(top)
                previous_bottom.extend(top)
                if bottom is top:
                    bottom = previous_bottom
        groups.extend(paragraphs)
        previous_bottom = bottom
    pages = [[] for _ in raw_pages]
    for group in groups:
        for sentence in sentences(group):
            pages[sentence.words[0][2] - 1].append(sentence)
    return pages


def digital_page(page):
    """Read visible PDF glyphs; page transformations also handle rotated/cropped PDFs."""
    coords = pdfium.PdfPosConv(page, (0, 0, 10000, 10000, 0))
    text_page = page.get_textpage()
    lines, line, token, boxes = [], [], [], []
    count = text_page.count_chars()
    for i in range(count + 1):
        char = (chr(pdfium_c.FPDFText_GetUnicode(text_page, i))
                if i < count else "\n")
        if not char.strip():
            if token and boxes:
                left = min(b[0] for b in boxes)
                bottom = min(b[1] for b in boxes)
                right = max(b[2] for b in boxes)
                top = max(b[3] for b in boxes)
                x, y = coords.to_bitmap(left, bottom)
                xx, yy = coords.to_bitmap(right, top)
                box = [max(0, min(x, xx)), max(0, min(y, yy)),
                       min(10000, max(x, xx)), min(10000, max(y, yy))]
                if box[0] < box[2] and box[1] < box[3]:
                    line.append(["".join(token), *box])
            token, boxes = [], []
            if char in "\r\n" and line:
                lines.append(line)
                line = []
        else:
            token.append(char)
            boxes.append(text_page.get_charbox(i))
    return lines


class IndexProblem(Exception):
    pass


def check_index_pages(pages):
    missing = []
    for number, page in enumerate(pages, 1):
        if not page:
            missing.append(number)
        for paragraph in page:
            if not paragraph:
                raise IndexProblem(f"Мәтін индексіндегі {number}-беттің абзацы бос.")
            for line in paragraph:
                if not line:
                    raise IndexProblem(f"Мәтін индексіндегі {number}-беттің жолы бос.")
                for token, x0, y0, x1, y1 in line:
                    if not (isinstance(token, str) and token.strip()
                            and 0 <= x0 < x1 <= 10000 and 0 <= y0 < y1 <= 10000):
                        raise IndexProblem(f"Мәтін индексіндегі {number}-беттің сөз деректері жарамсыз.")
    return missing


def read_book(path, sidecar):
    with PDFIUM_LOCK, pdfium.PdfDocument(path) as document:
        count = len(document)
        if sidecar.is_file():
            with gzip.open(sidecar, "rt", encoding="utf-8") as src:
                index = json.load(src)
            with path.open("rb") as src:
                digest = hashlib.file_digest(src, "sha256").hexdigest()
            if (index["format"] != 1 or index["sha256"] != digest
                    or index["page_count"] != count or len(index["pages"]) != count):
                raise IndexProblem("PDF пен мәтін индексі сәйкес келмейді.")
            raw_pages = index["pages"]
            missing = check_index_pages(raw_pages)
        else:
            raw_pages, missing = [], []
            for number, page in enumerate(document, 1):
                try:
                    lines = digital_page(page)
                    # A scanned page may have a selectable footer but no body text.
                    body = any(700 < word[2] < 9300 for line in lines for word in line)
                    if not body and any(page.get_objects(filter=[pdfium_c.FPDF_PAGEOBJ_IMAGE])):
                        missing.append(number)
                        lines = []
                    raw_pages.append([lines])
                finally:
                    page.close()
    # Running chapter titles are not part of the sentence below them.
    top_lines = Counter(line_text(para[0]) for page in raw_pages for para in page
                        if para and para[0][0][2] < 1200)
    headers = {line for line, n in top_lines.items() if n >= 3 and len(line) > 12
               and not line.endswith((".", "?", "!"))}
    pages = book_sentences(raw_pages, headers)
    if not any(pages) and missing:
        raise IndexProblem("Кітап мәтіні оқылмады. Сканерленген беттерге OCR индексі қажет.")
    if not any(any(paragraph for paragraph in paragraphs) for paragraphs in raw_pages):
        raise IndexProblem("PDF ішінде оқылатын мәтін жоқ.")
    return pages, missing


def cached_book(path):
    version = pdf_version(path.stat())
    sidecar = INDEXES / (path.name + ".json.gz")
    try:
        sidecar_version = pdf_version(sidecar.stat())
    except FileNotFoundError:
        sidecar_version = None
    key = (version, sidecar_version)
    with _cache_lock:
        if path not in _books or _books[path][0] != key:
            _books[path] = (key, read_book(path, sidecar))
        pages, missing = _books[path][1]
    return pages, missing, version


def relevance(text, pattern):
    if not text.endswith("?"):
        for match in pattern.finditer(text):
            tail = text[match.end():]
            if re.match(r"\s*(?:[—–−-]\s|дегеніміз\b)", tail, re.I):
                return 0 if match.start() == 0 else 1
            if re.match(r"\s+деп\s+(?:аталады|атайды|қарастырады)\b", tail, re.I):
                return 1
    return 2


def search_collection(directory, term):
    term = clean(term)
    pattern = re.compile(r"(?<!\w)" + re.escape(term) + r"[^\W\d_]*", re.I)
    buckets = [[], [], []]
    seen, notices = set(), []
    try:
        files = sorted((p for p in directory.iterdir() if p.suffix.casefold() == ".pdf"
                        and p.is_file() and not p.is_symlink()), key=lambda p: p.name.casefold())
    except OSError:
        return {"results": [], "notice": "Кітаптардың PDF қалтасын ашу мүмкін болмады."}
    for path in files:
        try:
            pages, missing, version = cached_book(path)
        except IndexProblem as exc:
            notices.append(f"{path.name}: {exc}")
            continue
        except Exception:
            logging.getLogger(__name__).warning("Cannot index %s", path, exc_info=True)
            notices.append(f"{path.name}: PDF файлын немесе мәтін индексін оқу мүмкін болмады.")
            continue
        if missing:
            numbers = ", ".join(map(str, missing))
            notices.append(f"{path.name}: {numbers} беттерінің мәтіні оқылмады.")
        for entries in pages:
            for sentence in entries:
                match = pattern.search(sentence.text)
                if not match or sentence.text.casefold() in seen:
                    continue
                seen.add(sentence.text.casefold())
                start, end = match.span()
                locations = [(page, box) for a, b, page, box in sentence.words if a < end and b > start]
                page = locations[0][0]
                rects = [[v / 10000 for v in box] for number, box in locations if number == page]
                hit = dict(book=path.name, book_id=path.name, version=version, page=page,
                           page_count=len(pages), before=sentence.text[:start], match=match.group(),
                           after=sentence.text[end:], rects=rects)
                buckets[relevance(sentence.text, pattern)].append(hit)
    if not files:
        notices.append("Кітапхана бос. books қалтасына PDF кітап қосыңыз.")
    return {"results": [hit for bucket in buckets for hit in bucket], "notice": " ".join(notices)}
