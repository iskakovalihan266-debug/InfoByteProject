from collections import defaultdict
from datetime import timedelta, timezone

from sqlalchemy import func, select

from ..service import Problem
from .models import Exam, ExamAnswer, Question, now
from .repository import get, lock_user
from .schemas import QuestionView


def utc(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def finish(exam, timestamp):
    if exam.completed_at is None:
        exam.score = sum(a.selected_option == a.snapshot["correct_option"] for a in exam.answers)
        exam.completed_at = min(timestamp, utc(exam.expires_at))


def settle_expired(db, uid):
    due = db.scalars(select(Exam).where(Exam.user_id == uid, Exam.completed_at.is_(None),
                                        Exam.expires_at <= now()).with_for_update()).all()
    for exam in due:
        finish(exam, now())
    if due:
        db.commit()


def expire_batch(factory):
    with factory() as db:
        due = db.scalars(select(Exam).where(Exam.completed_at.is_(None), Exam.expires_at <= now())
                         .order_by(Exam.expires_at).limit(100).with_for_update(skip_locked=True)).all()
        for exam in due:
            finish(exam, now())
        db.commit()
        return len(due)


def active(db, uid):
    return db.scalar(select(Exam).where(Exam.user_id == uid, Exam.completed_at.is_(None), Exam.expires_at > now()))


def owned(db, uid, exam_id):
    exam = db.scalar(select(Exam).where(Exam.user_id == uid, Exam.id == exam_id).with_for_update())
    if exam is None:
        raise Problem(404, "Сынақ табылмады.")
    if exam.completed_at is None and utc(exam.expires_at) <= now():
        finish(exam, now())
        db.commit()
    return exam


def summary(exam):
    total = len(exam.answers)
    return dict(id=exam.id, started_at=utc(exam.started_at), expires_at=utc(exam.expires_at),
                completed_at=utc(exam.completed_at) if exam.completed_at else None, score=exam.score,
                total=total, percent=round(100*exam.score/total,1) if exam.score is not None else None)


def view(exam, review=False):
    data = summary(exam)
    questions = []
    topics = defaultdict(lambda: [0,0])
    for answer in exam.answers:
        item = QuestionView.model_validate(answer.snapshot).model_dump()
        item.update(selected_option=answer.selected_option, marked_for_review=answer.marked_for_review)
        if review:
            item.update(correct_option=answer.snapshot["correct_option"], explanation=answer.snapshot["explanation"])
            topics[item["topic"]][0] += item["selected_option"] == item["correct_option"]
            topics[item["topic"]][1] += 1
        questions.append(item)
    if review:
        return dict(**data, questions=questions, incorrect=data["total"]-exam.score,
                    unanswered=sum(a.selected_option is None for a in exam.answers),
                    topics=[dict(title=t, correct=c, total=n) for t,(c,n) in topics.items()])
    return dict(**data, questions=questions, server_now=now())


def start(db, uid):
    settle_expired(db, uid)
    lock_user(db, uid)
    exam = active(db, uid)
    if exam is None:
        questions = db.scalars(select(Question).order_by(func.random()).limit(20)).all()
        if len(questions) < 20:
            raise Problem(409, "Сынақ үшін банкте кемінде 20 сұрақ болуы керек.")
        t = now()
        exam = Exam(user_id=uid, started_at=t, expires_at=t+timedelta(minutes=30))
        for index, q in enumerate(questions):
            snapshot = QuestionView.model_validate(q).model_dump()
            snapshot.update(correct_option=q.correct_option, explanation=q.explanation)
            exam.answers.append(ExamAnswer(position=index, question_id=q.id, snapshot=snapshot))
        db.add(exam)
    db.commit()
    return view(exam)


def answer(db, uid, exam_id, data):
    exam = owned(db, uid, exam_id)
    if exam.completed_at:
        raise Problem(409, "Сынақ аяқталды.")
    row = next((a for a in exam.answers if a.question_id == data.question_id), None)
    if row is None:
        raise Problem(404, "Сұрақ осы сынаққа кірмейді.")
    row.selected_option = data.selected_option
    row.marked_for_review = data.marked_for_review
    db.commit()
    return view(exam)


def finish_exam(db, uid, exam_id):
    exam = owned(db, uid, exam_id)
    finish(exam, now())
    db.commit()
    return summary(exam)


def result(db, uid, exam_id):
    exam = owned(db, uid, exam_id)
    if not exam.completed_at or active(db, uid):
        raise Problem(409, "Жауаптарды көру үшін ағымдағы сынақты аяқтаңыз.")
    return view(exam, review=True)


def check(db, uid, data):
    if active(db, uid):
        raise Problem(409, "Жауаптарды тексеру үшін ағымдағы сынақты аяқтаңыз.")
    return get(db, Question, data.question_id)


def history(db, uid):
    settle_expired(db, uid)
    return [summary(e) for e in db.scalars(select(Exam).where(Exam.user_id == uid)
                                           .order_by(Exam.started_at.desc()))]
