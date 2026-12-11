"""AI explanations for wrong answers in the mistakes notebook (Қателер дәптері).

The OpenAI API key is read from OPENAI_API_KEY (backend/.env or the process
environment) and never reaches the browser: the page asks this endpoint, and only
this server talks to OpenAI. OPENAI_MODEL optionally overrides the model.
"""
import logging
import os
from collections import OrderedDict
from threading import Lock
from uuid import UUID

import openai
from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field
from sqlalchemy.orm import Session

from . import config
from .database import get_db
from .quiz import _load_owned
from .routes import current_user
from .schemas import Input

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["AI талдау"])

DEFAULT_MODEL = "gpt-5.5"
LETTERS = "ABCD"
NOT_CONFIGURED = (
    "AI талдау әлі қосылмаған. backend/.env файлындағы OPENAI_API_KEY жолына "
    "API кілтін жазып, серверді қайта іске қосыңыз."
)

SYSTEM_PROMPT = """You are a patient informatics tutor helping a Kazakh school student prepare for the ҰБТ (Unified National Testing). The student answered a multiple-choice question incorrectly and wants to understand why.

Write the whole answer in Kazakh (Cyrillic script). Keep it short: 3–6 sentences, about 80–140 words. Use plain text only: no Markdown, no headings, no bullet symbols, no bold. Code, numbers and values may appear as written in the question.

Explain why the correct answer is correct; if the question contains code, trace its execution briefly, step by step. Then name the specific misunderstanding that most likely leads to the student's choice, without blaming the student. End with one short, practical tip for similar questions. The correct answer given to you is authoritative: do not dispute it."""

_cache: "OrderedDict[tuple[UUID, int], str]" = OrderedDict()
_cache_lock = Lock()
_CACHE_SIZE = 500
_client: openai.OpenAI | None = None


class AiAnalysisInput(Input):
    attempt_id: UUID
    question_id: int = Field(gt=0)


def _get_client() -> openai.OpenAI:
    global _client
    if _client is None:
        key = os.getenv("OPENAI_API_KEY", "").strip()
        if not key:
            raise HTTPException(503, NOT_CONFIGURED)
        _client = openai.OpenAI(api_key=key, timeout=90.0)
    return _client


def _prompt(question) -> str:
    options = "\n".join(
        f"{LETTERS[i] if i < len(LETTERS) else i + 1}) {text}"
        for i, text in enumerate(question.options)
    )
    correct = question.correct_option
    selected = question.selected_option
    chosen = (
        "The student did not answer this question."
        if selected is None
        else f"Student's answer: {LETTERS[selected]}) {question.options[selected]}"
    )
    return (
        f"Topic: {question.topic}\n"
        f"Level: {question.level or 'not specified'}\n\n"
        f"Question:\n{question.question_text}\n\n"
        f"Options:\n{options}\n\n"
        f"Correct answer: {LETTERS[correct]}) {question.options[correct]}\n"
        f"{chosen}"
    )


@router.post("/mistakes/ai-analysis")
def ai_analysis(
    data: AiAnalysisInput,
    db: Session = Depends(get_db),
    user=Depends(current_user),
):
    attempt = _load_owned(db, data.attempt_id, user.id)
    question = next(
        (row for row in attempt.questions if row.question_id == data.question_id), None
    )
    if (
        attempt.status != "completed"
        or question is None
        or question.selected_option == question.correct_option
    ):
        raise HTTPException(404, "Қате жауап табылмады.")

    key = (attempt.id, question.question_id)
    with _cache_lock:
        if key in _cache:
            _cache.move_to_end(key)
            return {"analysis": _cache[key]}

    try:
        response = _get_client().responses.create(
            model=os.getenv("OPENAI_MODEL", "").strip() or DEFAULT_MODEL,
            instructions=SYSTEM_PROMPT,
            input=_prompt(question),
            max_output_tokens=4000,  # reasoning models spend part of this before the answer
            store=False,  # do not keep students' answers on OpenAI's side
        )
    except (openai.AuthenticationError, openai.PermissionDeniedError):
        raise HTTPException(503, NOT_CONFIGURED)
    except openai.RateLimitError:
        raise HTTPException(503, "AI қазір бос емес немесе есептік жазбада қаражат бітті. Кейінірек қайталап көріңіз.")
    except openai.APIStatusError as error:
        log.warning("OpenAI API error %s (request %s): %s",
                    error.status_code, error.request_id, error.message)
        raise HTTPException(502, "AI талдауын алу мүмкін болмады. Кейінірек қайталап көріңіз.")
    except openai.APIConnectionError:
        raise HTTPException(502, "AI қызметіне қосылу мүмкін болмады. Интернетті тексеріңіз.")

    text = (response.output_text or "").strip()
    if not text:
        raise HTTPException(502, "AI бұл сұраққа түсіндірме бере алмады.")

    with _cache_lock:
        _cache[key] = text
        while len(_cache) > _CACHE_SIZE:
            _cache.popitem(last=False)
    return {"analysis": text}
