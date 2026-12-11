import json
import tempfile
import unittest
from pathlib import Path

from backend.reading import sync_book_catalog


class BookCatalogSyncTests(unittest.TestCase):
    def test_adds_new_pdfs_and_preserves_curated_entries(self):
        with tempfile.TemporaryDirectory() as directory:
            books = Path(directory)
            catalog = books / "catalog.json"
            original = {
                "id": "curated-book",
                "title": "Curated title",
                "subject": "Informatics",
                "file": "old.pdf",
            }
            catalog.write_text(json.dumps([original]), encoding="utf-8")
            (books / "old.pdf").write_bytes(b"old")
            (books / "New_Book-2026.PDF").write_bytes(b"new")
            (books / "notes.txt").write_text("not a book", encoding="utf-8")

            added = sync_book_catalog(books, catalog)
            entries = json.loads(catalog.read_text(encoding="utf-8"))

            self.assertEqual(entries[0], original)
            self.assertEqual(
                added,
                [{"id": "auto-new-book-2026", "title": "New Book 2026", "file": "New_Book-2026.PDF"}],
            )
            self.assertEqual(entries[1], added[0])

    def test_repeated_sync_does_not_duplicate_a_book(self):
        with tempfile.TemporaryDirectory() as directory:
            books = Path(directory)
            catalog = books / "catalog.json"
            (books / "954.pdf").write_bytes(b"pdf")

            first = sync_book_catalog(books, catalog)
            second = sync_book_catalog(books, catalog)
            entries = json.loads(catalog.read_text(encoding="utf-8"))

            self.assertEqual(first, [{"id": "auto-954", "title": "954", "file": "954.pdf"}])
            self.assertEqual(second, [])
            self.assertEqual(len(entries), 1)

    def test_generated_id_does_not_replace_an_existing_id(self):
        with tempfile.TemporaryDirectory() as directory:
            books = Path(directory)
            catalog = books / "catalog.json"
            catalog.write_text(
                json.dumps([{"id": "auto-new", "title": "Other", "file": "other.pdf"}]),
                encoding="utf-8",
            )
            (books / "new.pdf").write_bytes(b"new")

            added = sync_book_catalog(books, catalog)

            self.assertEqual(added[0]["id"], "auto-new-2")


if __name__ == "__main__":
    unittest.main()
