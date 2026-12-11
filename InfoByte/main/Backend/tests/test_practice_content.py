"""Only repository-authored constants are executed in these offline curriculum tests."""
import io
import unittest
from collections import Counter
from contextlib import redirect_stdout
from unittest.mock import patch

from backend.practice.lesson_bank import LESSONS
from backend.practice.problem_bank import PROBLEMS
from backend.practice.question_bank import QUESTIONS, OUT, ERRORS, LOOPS


def output(code, data=""):
    sink = io.StringIO()
    with patch("sys.stdin", io.StringIO(data + "\n")), redirect_stdout(sink):
        exec(compile(code, "<authored curriculum>", "exec"), {})
    return sink.getvalue().rstrip("\n")


class CurriculumTest(unittest.TestCase):
    def test_reference_solutions(self):
        self.assertEqual(len({p.slug for p in PROBLEMS}), 30)
        for p in PROBLEMS:
            self.assertGreaterEqual(len(p.fixtures), 8)
            self.assertEqual(len(p.examples), 3)
            for i, (value, expected) in enumerate(p.fixtures):
                with self.subTest(problem=p.slug, case=i+1):
                    self.assertEqual(output(p.read + "\n" + p.solve, value), expected)

    def test_lessons(self):
        self.assertEqual(len(LESSONS), 15)
        for _, _, _, _, examples, _, _, related in LESSONS:
            self.assertTrue(related)
            self.assertGreaterEqual(len(examples), 2)
            for code, expected, _ in examples:
                self.assertEqual(output(code), expected)

    def test_question_keys(self):
        self.assertEqual(list(Counter(q[0] for q in QUESTIONS).values()), [3,4,4,5,4,4,4,2])
        for topic, question, code, choices, key, _ in QUESTIONS:
            with self.subTest(question=code):
                self.assertEqual(len(set(choices)), 4)
                if topic == ERRORS and "a[2]" in code:
                    with self.assertRaises(IndexError):
                        output(code)
                    answer = "IndexError"
                elif topic == ERRORS:
                    self.assertEqual(output(code + "\n" + choices[key]), "7")
                    continue
                elif topic == LOOPS and "неше рет" in question:
                    answer = str(len(output(code).splitlines()))
                elif "соңғы мәні" in question:
                    answer = output(code + "\nprint(x)")
                else:
                    answer = output(code)
                self.assertEqual(answer, choices[key])
