from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..schemas import Input

Difficulty = Literal["Easy", "Medium", "Hard"]
Verdict = Literal["Accepted", "Wrong Answer", "Time Limit Exceeded", "Memory Limit Exceeded",
                  "Runtime Error", "Syntax Error", "Internal Error", "Pending", "Processing"]
Short = Annotated[str, Field(min_length=1, max_length=300)]
Body = Annotated[str, Field(min_length=1, max_length=20480)]
Option = Annotated[int, Field(ge=0, le=3)]


class View(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class TopicView(View):
    id: int
    title: str
    slug: str
    order_index: int


class ProblemRow(View):
    id: int
    slug: str
    title: str
    title_en: str
    topic_id: int
    topic: str
    difficulty: Difficulty
    xp_reward: int
    solved: bool
    acceptance_rate: float | None


class ProblemPage(View):
    items: list[ProblemRow]
    total: int


class Sample(View):
    input_data: str
    expected_output: str
    explanation: str


class ProblemDetail(ProblemRow):
    description: str
    input_format: str
    output_format: str
    constraints: str
    starter_code: str
    examples: list[Sample]


class Solution(View):
    reference_solution: str
    solution_explanation: str
    time_complexity: str
    space_complexity: str


class ProblemWrite(Input):
    topic_id: int
    slug: str = Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=100)
    title: Short
    title_en: Short
    difficulty: Difficulty
    description: Body
    input_format: Body
    output_format: Body
    constraints: Body
    starter_code: Body
    reference_solution: Body
    solution_explanation: Body
    time_complexity: Short
    space_complexity: Short
    hints: list[Short] = Field(min_length=2, max_length=10)
    is_published: bool = False


class CaseWrite(Input):
    input_data: str = Field(max_length=16384)
    expected_output: str = Field(max_length=65536)
    explanation: str = Field(default="", max_length=2000)
    is_hidden: bool

    @field_validator("input_data", "expected_output")
    @classmethod
    def byte_limits(cls, value, info):
        limit = 16384 if info.field_name == "input_data" else 65536
        if len(value.encode()) > limit:
            raise ValueError("UTF-8 дерегі тым үлкен.")
        return value


class Code(Input):
    problem_id: int = Field(gt=0)
    source_code: Body
    request_id: UUID = Field(default_factory=uuid4)

    @field_validator("source_code")
    @classmethod
    def source_size(cls, value):
        if not value.strip() or len(value.encode()) > 20480 or "\0" in value:
            raise ValueError("Код 1–20480 байт болуы керек.")
        return value


class Run(Code):
    custom_input: str | None = Field(default=None, max_length=16384)

    @field_validator("custom_input")
    @classmethod
    def input_size(cls, value):
        if value is not None and len(value.encode()) > 16384:
            raise ValueError("Енгізу 16 KiB шегінен асты.")
        return value


class CaseResult(View):
    verdict: Verdict
    stdout: str
    error: str
    input_data: str
    expected_output: str | None
    execution_time: float
    memory_usage: int


class ExecutionView(View):
    verdict: Verdict
    passed_tests: int
    total_tests: int
    execution_time: float
    memory_usage: int
    xp_earned: int = 0
    cases: list[CaseResult]
    submission_id: int | None = None


class SubmissionRow(View):
    id: int
    problem_id: int
    title: str
    slug: str
    verdict: Verdict
    passed_tests: int
    total_tests: int
    execution_time: float
    memory_usage: int
    xp_earned: int
    created_at: datetime


class SubmissionDetail(SubmissionRow):
    source_code: str


class LessonRow(View):
    id: int
    topic_id: int
    title: str
    completed: bool


class Example(View):
    code: str
    output: str
    explanation: str


class LessonDetail(LessonRow):
    theory: str
    syntax: str
    examples: list[Example]
    mistake: str
    exam_rule: str
    related: list[ProblemRow]


class Award(View):
    xp_earned: int


class QuestionView(View):
    id: int
    topic: str
    difficulty: Difficulty
    question: str
    code_snippet: str
    options: list[str]


class Check(Input):
    question_id: int
    selected_option: Option


class Key(View):
    correct_option: int
    explanation: str


class Answer(Input):
    question_id: int
    selected_option: Option | None
    marked_for_review: bool = False


class ExamQuestion(QuestionView):
    selected_option: int | None
    marked_for_review: bool


class ReviewedQuestion(ExamQuestion, Key):
    pass


class ExamSummary(View):
    id: UUID
    started_at: datetime
    expires_at: datetime
    completed_at: datetime | None
    score: int | None
    total: int
    percent: float | None


class ExamView(ExamSummary):
    server_now: datetime
    questions: list[ExamQuestion]


class TopicScore(View):
    title: str
    correct: int
    total: int


class ExamResult(ExamSummary):
    incorrect: int
    unanswered: int
    topics: list[TopicScore]
    questions: list[ReviewedQuestion]


class Progress(View):
    username: str
    total: int
    solved: int
    by_difficulty: dict[str, int]
    submissions: int
    accepted: int
    acceptance_rate: float
    xp: int
    streak: int
    longest_streak: int
    completed_lessons: int
    total_lessons: int
    average_exam_score: float | None
    topic_mastery: list[TopicScore]
    activity: dict[str, int]
    recent: list[SubmissionRow]
    exams: list[ExamSummary]


class Ranking(View):
    rank: int
    username: str
    xp: int
    solved: int
    streak: int


class Identifier(View):
    id: int


class TutorRequest(Code):
    mode: Literal["explain", "error", "hint", "review", "complexity"]
    error_message: str = Field(default="", max_length=3000)


class TutorResponse(View):
    explanation: str


class Access(View):
    is_admin: bool


class AdminEntry(View):
    id: int
    title: str


class AdminCatalog(View):
    problems: list[AdminEntry]
    lessons: list[AdminEntry]
    questions: list[AdminEntry]
    verdicts: dict[str, int]


class AdminCase(CaseWrite):
    id: int


class AdminProblem(ProblemWrite):
    id: int
    cases: list[AdminCase]


class LessonWrite(Input):
    topic_id: int
    title: Short
    theory: Body
    syntax: Body
    examples: list[Example] = Field(min_length=2, max_length=10)
    mistake: Body
    exam_rule: Body
    related_slugs: list[Short] = Field(min_length=1, max_length=30)


class QuestionWrite(Input):
    topic: Short
    difficulty: Difficulty
    question: Body
    code_snippet: str = Field(max_length=20480)
    options: list[Short] = Field(min_length=4, max_length=4)
    correct_option: Option
    explanation: Body

    @field_validator("options")
    @classmethod
    def distinct_options(cls, values):
        if len(set(values)) != 4:
            raise ValueError("Төрт жауап нұсқасы әртүрлі болуы керек.")
        return values
