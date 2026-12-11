"""Regression checks for the scanned 9th-grade textbook. Run from main/Backend
with python -m unittest backend.check_search.
"""
import unittest

from .pdf_access import BOOKS
from .pdf_search import search_collection


class ScannedBookSearchTest(unittest.TestCase):
    def test_results_are_unique_case_insensitive_sentences(self):
        upper = search_collection(BOOKS, "Алгоритм")
        self.assertFalse(upper["notice"])
        self.assertEqual(upper, search_collection(BOOKS, "алгоритм"))
        sentences = [row["before"] + row["match"] + row["after"] for row in upper["results"]]
        self.assertGreaterEqual(len(sentences), 10)
        self.assertEqual(len(sentences), len(set(s.casefold() for s in sentences)))

    def test_two_printed_sentences_point_to_different_words_on_page_96(self):
        # Relative heights measured on the original PDF page (top to bottom).
        targets = {
            "Бір өлшемді массив элементтерін сұрыптау алгоритмдерін қолданып, "
            "өсу немесе кему ретімен қалай сұрыптауға болады?": (0.16, 0.20),
            "Өткен тақырыптарда біртипті деректердің арасынан бізге қажетті "
            "қасиеті бар элементті сызықтық алгоритмдер арқылы іздеумен таныстық.": (0.41, 0.46),
        }
        rows = search_collection(BOOKS, "алгоритм")["results"]
        hits = {r["before"] + r["match"] + r["after"]: r for r in rows
                if r["book_id"] == "394.pdf" and r["page"] == 96}
        for sentence, (low, high) in targets.items():
            with self.subTest(sentence=sentence):
                self.assertIn(sentence, hits)
                left, top, right, bottom = hits[sentence]["rects"][0]
                self.assertTrue(0 <= left < right <= 1)
                self.assertTrue(low < top < bottom < high)
