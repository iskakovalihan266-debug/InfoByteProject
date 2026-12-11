from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, Index, JSON, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..models import Base


def now():
    return datetime.now(timezone.utc)


def timestamp():
    return mapped_column(DateTime(timezone=True), default=now)


def owner(**kwargs):
    return mapped_column(ForeignKey("users.id", ondelete="CASCADE"), **kwargs)


class PracticeAdmin(Base):
    __tablename__ = "practice_admins"
    user_id: Mapped[UUID] = owner(primary_key=True)


class Topic(Base):
    __tablename__ = "practice_topics"
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(100), unique=True)
    title: Mapped[str]
    order_index: Mapped[int]


class Lesson(Base):
    __tablename__ = "practice_lessons"
    id: Mapped[int] = mapped_column(primary_key=True)
    topic_id: Mapped[int] = mapped_column(ForeignKey(Topic.id), unique=True)
    title: Mapped[str]
    theory: Mapped[str] = mapped_column(Text)
    syntax: Mapped[str] = mapped_column(Text)
    examples: Mapped[list] = mapped_column(JSON)
    mistake: Mapped[str]
    exam_rule: Mapped[str]
    related_slugs: Mapped[list] = mapped_column(JSON)


class Challenge(Base):
    __tablename__ = "practice_problems"
    id: Mapped[int] = mapped_column(primary_key=True)
    topic_id: Mapped[int] = mapped_column(ForeignKey(Topic.id), index=True)
    slug: Mapped[str] = mapped_column(String(100), unique=True)
    title: Mapped[str]
    title_en: Mapped[str]
    description: Mapped[str] = mapped_column(Text)
    difficulty: Mapped[str] = mapped_column(String(10))
    input_format: Mapped[str]
    output_format: Mapped[str]
    constraints: Mapped[str]
    starter_code: Mapped[str] = mapped_column(Text)
    reference_solution: Mapped[str] = mapped_column(Text)
    solution_explanation: Mapped[str]
    time_complexity: Mapped[str]
    space_complexity: Mapped[str]
    hints: Mapped[list] = mapped_column(JSON)
    xp_reward: Mapped[int]
    is_published: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = timestamp()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
    cases: Mapped[list["TestCase"]] = relationship(order_by="TestCase.id", cascade="all, delete-orphan")


class TestCase(Base):
    __tablename__ = "practice_test_cases"
    id: Mapped[int] = mapped_column(primary_key=True)
    problem_id: Mapped[int] = mapped_column(ForeignKey(Challenge.id, ondelete="CASCADE"), index=True)
    input_data: Mapped[str] = mapped_column(Text)
    expected_output: Mapped[str] = mapped_column(Text)
    explanation: Mapped[str]
    is_hidden: Mapped[bool]


class Execution(Base):
    """Durable run/submit reservations enforce limits across web workers."""
    __tablename__ = "practice_executions"
    __table_args__ = (UniqueConstraint("user_id", "request_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[UUID]
    user_id: Mapped[UUID] = owner(index=True)
    problem_id: Mapped[int] = mapped_column(ForeignKey(Challenge.id))
    kind: Mapped[str]
    created_at: Mapped[datetime] = timestamp()
    active: Mapped[bool] = mapped_column(default=True)


class Submission(Base):
    __tablename__ = "practice_submissions"
    id: Mapped[int] = mapped_column(ForeignKey(Execution.id), primary_key=True, autoincrement=False)
    user_id: Mapped[UUID] = owner(index=True)
    problem_id: Mapped[int] = mapped_column(ForeignKey(Challenge.id), index=True)
    source_code: Mapped[str] = mapped_column(Text)
    verdict: Mapped[str]
    passed_tests: Mapped[int]
    total_tests: Mapped[int]
    execution_time: Mapped[float]
    memory_usage: Mapped[int]
    xp_earned: Mapped[int]
    created_at: Mapped[datetime] = timestamp()


class XPEvent(Base):
    """A first solve or completed lesson has one immutable award."""
    __tablename__ = "practice_xp_events"
    __table_args__ = (UniqueConstraint("user_id", "event_type", "source_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = owner(index=True)
    event_type: Mapped[str]
    source_id: Mapped[int]
    xp_amount: Mapped[int]
    created_at: Mapped[datetime] = timestamp()


class Question(Base):
    __tablename__ = "practice_quiz_questions"
    id: Mapped[int] = mapped_column(primary_key=True)
    seed_key: Mapped[str | None] = mapped_column(String(24), unique=True)
    topic: Mapped[str]
    difficulty: Mapped[str]
    question: Mapped[str]
    code_snippet: Mapped[str]
    options: Mapped[list] = mapped_column(JSON)
    correct_option: Mapped[int]
    explanation: Mapped[str]


class Exam(Base):
    __tablename__ = "practice_exam_attempts"
    __table_args__ = (Index("ix_practice_open_expiry", "expires_at", postgresql_where=text("completed_at IS NULL")),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = owner(index=True)
    started_at: Mapped[datetime] = timestamp()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    score: Mapped[int | None]
    answers: Mapped[list["ExamAnswer"]] = relationship(order_by="ExamAnswer.position", cascade="all, delete-orphan")


class ExamAnswer(Base):
    __tablename__ = "practice_exam_answers"
    exam_id: Mapped[UUID] = mapped_column(ForeignKey(Exam.id, ondelete="CASCADE"), primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey(Question.id))
    snapshot: Mapped[dict] = mapped_column(JSON)
    selected_option: Mapped[int | None]
    marked_for_review: Mapped[bool] = mapped_column(default=False)
