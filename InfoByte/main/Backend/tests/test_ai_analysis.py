import os
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4


TEST_ENV = {
    "DATABASE_URL": "postgresql+psycopg://unused@127.0.0.1:1/InfoByte",
    # backend.service reads this once at import; keep it identical to test_auth.py.
    "JWT_SECRET": "InfoByte-test-JWT-secret-not-for-production-2026",
}
with patch.dict(os.environ, TEST_ENV):
    from backend import ai_analysis as module


class AiAnalysisTests(unittest.TestCase):
    def setUp(self):
        module._cache.clear()
        module._client = None

    def tearDown(self):
        module._cache.clear()
        module._client = None

    def test_prompt_contains_question_answers_and_student_choice(self):
        question = SimpleNamespace(
            topic="Python",
            level="Орташа",
            question_text="print(2 + 3) нәтижесі қандай?",
            options=["4", "5", "6", "23"],
            correct_option=1,
            selected_option=3,
        )

        prompt = module._prompt(question)

        self.assertIn("Question:\nprint(2 + 3) нәтижесі қандай?", prompt)
        self.assertIn("Correct answer: B) 5", prompt)
        self.assertIn("Student's answer: D) 23", prompt)

    def test_wrong_answer_calls_openai_once_and_caches_result(self):
        question = SimpleNamespace(
            question_id=7,
            topic="Python",
            level="Жеңіл",
            question_text="2 + 2 = ?",
            options=["3", "4", "5", "6"],
            correct_option=1,
            selected_option=0,
        )
        attempt = SimpleNamespace(
            id=uuid4(), status="completed", questions=[question]
        )
        user = SimpleNamespace(id=uuid4())
        create = Mock(return_value=SimpleNamespace(output_text="Дұрыс жауап — 4."))
        client = SimpleNamespace(responses=SimpleNamespace(create=create))
        data = module.AiAnalysisInput(
            attempt_id=attempt.id, question_id=question.question_id
        )

        with (
            patch.object(module, "_load_owned", return_value=attempt),
            patch.object(module, "_get_client", return_value=client),
            patch.dict(os.environ, {"OPENAI_MODEL": ""}),
        ):
            first = module.ai_analysis(data, db=Mock(), user=user)
            second = module.ai_analysis(data, db=Mock(), user=user)

        self.assertEqual(first, {"analysis": "Дұрыс жауап — 4."})
        self.assertEqual(second, first)
        create.assert_called_once()
        request = create.call_args.kwargs
        self.assertEqual(request["model"], module.DEFAULT_MODEL)
        self.assertFalse(request["store"])
        self.assertIn("Correct answer: B) 4", request["input"])


if __name__ == "__main__":
    unittest.main()
