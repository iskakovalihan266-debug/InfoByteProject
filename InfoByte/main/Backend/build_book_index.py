"""Build an OCR sidecar for a scanned textbook.

Install tesserocr, Pillow and pypdfium2, and install Tesseract's kaz and eng
traineddata in TESSDATA_PREFIX. Run python build_book_index.py path/to/book.pdf.
Coordinates in the index are relative to the rendered PDF, including rotation.
"""
import argparse
import gzip
import hashlib
import json
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from tempfile import NamedTemporaryFile

import pypdfium2 as pdfium
import tesserocr
from PIL import Image, ImageChops


def init_worker(filename, tessdata, language):
    global document, engine
    document = pdfium.PdfDocument(filename)
    engine = tesserocr.PyTessBaseAPI(path=tessdata, lang=language)


def recognize_image(image, layout):
    width, height = image.size
    engine.SetPageSegMode(layout)
    engine.SetImage(image)
    engine.SetSourceResolution(288)
    paragraphs = []
    last_line = last_paragraph = None
    for row in engine.GetTSVText(0).splitlines():
        cells = row.split("\t", 11)
        if len(cells) != 12 or cells[0] != "5" or not cells[-1].strip():
            continue
        left, top, w, h = map(int, cells[6:10])
        paragraph, line = tuple(cells[2:4]), tuple(cells[2:5])
        if paragraph != last_paragraph:
            paragraphs.append([])
        if line != last_line:
            paragraphs[-1].append([])
        box = [round(v * 10000 / size) for v, size in
               zip((left, top, left + w, top + h), (width, height, width, height))]
        paragraphs[-1][-1].append([cells[-1], *box])
        last_line, last_paragraph = line, paragraph
    return paragraphs


def recognize(number):
    page = document[number]
    try:
        # Render the displayed page so word boxes include the PDF crop and rotation.
        # The lightest color channel suppresses the translucent coloured watermark.
        bitmap = page.render(scale=4 / 3)
        try:
            r, g, b = bitmap.to_pil().convert("RGB").split()
        finally:
            bitmap.close()
        gray = ImageChops.lighter(ImageChops.lighter(r, g), b)
        image = gray.resize((gray.width * 3, gray.height * 3), Image.Resampling.LANCZOS)
        paragraphs = recognize_image(image, tesserocr.PSM.AUTO)
        if not paragraphs:
            # Automatic layout can reject tables of contents with dotted leaders.
            paragraphs = recognize_image(image, tesserocr.PSM.SPARSE_TEXT)
        engine.ClearAdaptiveClassifier()
        return paragraphs
    finally:
        page.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--tessdata", default=os.getenv("TESSDATA_PREFIX"))
    parser.add_argument("--language", default="kaz+eng")
    parser.add_argument("--workers", default=4, type=int)
    args = parser.parse_args()
    os.environ.setdefault("OMP_THREAD_LIMIT", "1")
    with args.pdf.open("rb") as source:
        fingerprint = hashlib.file_digest(source, "sha256").hexdigest()
    with pdfium.PdfDocument(args.pdf) as doc:
        count = len(doc)
    with ProcessPoolExecutor(max_workers=args.workers, initializer=init_worker,
                             initargs=(str(args.pdf), args.tessdata, args.language)) as pool:
        pages = []
        for page in pool.map(recognize, range(count)):
            pages.append(page)
            if len(pages) % 20 == 0:
                print(f"{len(pages)} / {count}", flush=True)
    path = Path(__file__).resolve().parent / "book_indexes" / (args.pdf.name + ".json.gz")
    path.parent.mkdir(exist_ok=True)
    data = dict(format=1, sha256=fingerprint, page_count=count, pages=pages)
    with args.pdf.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != fingerprint:
            raise RuntimeError("The source PDF changed during OCR. Run the indexer again.")
    with NamedTemporaryFile(dir=path.parent, delete=False) as scratch:
        temporary = Path(scratch.name)
    try:
        with gzip.open(temporary, "wt", encoding="utf-8") as out:
            json.dump(data, out, ensure_ascii=False, separators=(",", ":"))
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    print(f"{count} pages saved to {path}", flush=True)


if __name__ == "__main__":
    main()
