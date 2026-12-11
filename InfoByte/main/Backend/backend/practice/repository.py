from sqlalchemy import and_, case, func, select

from ..models import User
from ..service import Problem
from .models import Challenge, Lesson, Submission, Topic, XPEvent


def get(db, model, key):
    row = db.get(model, key)
    if row is None:
        raise Problem(404, "Жазба табылмады.")
    return row


def published(db, key):
    row = get(db, Challenge, key)
    if not row.is_published:
        raise Problem(404, "Есеп табылмады.")
    return row


def lock_user(db, uid):
    db.execute(select(User.id).where(User.id == uid).with_for_update()).scalar_one()


def award(db, uid, kind, source, amount):
    # Caller holds this user's row lock until both the award and activity commit.
    exists = db.scalar(select(XPEvent.id).where(XPEvent.user_id == uid, XPEvent.event_type == kind,
                                                XPEvent.source_id == source))
    if exists:
        return 0
    db.add(XPEvent(user_id=uid, event_type=kind, source_id=source, xp_amount=amount))
    return amount


def problem_rows(db, uid, topic=None, difficulty=None, solved=None, search="", slugs=None):
    stats = select(Submission.problem_id.label("pid"), func.count().label("attempts"),
                   func.sum(case((Submission.verdict == "Accepted", 1), else_=0)).label("accepted")
                   ).group_by(Submission.problem_id).subquery()
    query = select(Challenge, Topic.title, XPEvent.id, stats.c.attempts, stats.c.accepted).join(
        Topic, Topic.id == Challenge.topic_id).outerjoin(XPEvent, and_(XPEvent.user_id == uid,
        XPEvent.event_type == "solve", XPEvent.source_id == Challenge.id)).outerjoin(
        stats, stats.c.pid == Challenge.id).where(Challenge.is_published.is_(True))
    if topic is not None:
        query = query.where(Challenge.topic_id == topic)
    if difficulty:
        query = query.where(Challenge.difficulty == difficulty)
    if solved is not None:
        query = query.where(XPEvent.id.is_not(None) if solved else XPEvent.id.is_(None))
    if search:
        query = query.where(Challenge.title.icontains(search, autoescape=True) |
                            Challenge.title_en.icontains(search, autoescape=True))
    if slugs is not None:
        query = query.where(Challenge.slug.in_(slugs))
    return query.order_by(Challenge.id)


def row_view(row):
    p, topic, award_id, count, passed = row
    return dict(id=p.id, slug=p.slug, title=p.title, title_en=p.title_en, topic_id=p.topic_id,
                topic=topic, difficulty=p.difficulty, xp_reward=p.xp_reward, solved=award_id is not None,
                acceptance_rate=round(100*passed/count, 1) if count and count >= 5 else None)


def problem_page(db, uid, offset, limit, **filters):
    query = problem_rows(db, uid, **filters)
    return dict(total=db.scalar(select(func.count()).select_from(query.order_by(None).subquery())),
                items=[row_view(r) for r in db.execute(query.offset(offset).limit(limit))])


def problem_detail(db, uid, slug):
    row = db.execute(problem_rows(db, uid, slugs=[slug])).first()
    if not row:
        raise Problem(404, "Есеп табылмады.")
    p = row[0]
    return dict(**row_view(row), description=p.description, input_format=p.input_format,
                output_format=p.output_format, constraints=p.constraints, starter_code=p.starter_code,
                examples=[c for c in p.cases if not c.is_hidden])


def lessons(db, uid, lesson_id=None):
    query = select(Lesson, XPEvent.id).join(Topic, Topic.id == Lesson.topic_id).outerjoin(
        XPEvent, and_(XPEvent.user_id == uid, XPEvent.event_type == "lesson", XPEvent.source_id == Lesson.id)
        ).order_by(Topic.order_index)
    if lesson_id is not None:
        query = query.where(Lesson.id == lesson_id)
    result = []
    for lesson, event in db.execute(query):
        item = dict(id=lesson.id, title=lesson.title, topic_id=lesson.topic_id, completed=bool(event))
        if lesson_id is not None:
            item.update(theory=lesson.theory, syntax=lesson.syntax, examples=lesson.examples,
                        mistake=lesson.mistake, exam_rule=lesson.exam_rule,
                        related=[row_view(r) for r in db.execute(problem_rows(db, uid, slugs=lesson.related_slugs))])
        result.append(item)
    return result


def submissions(db, uid, limit=20, offset=0, problem_id=None, submission_id=None):
    query = select(Submission, Challenge).join(Challenge, Challenge.id == Submission.problem_id
               ).where(Submission.user_id == uid).order_by(Submission.id.desc())
    if problem_id is not None:
        query = query.where(Submission.problem_id == problem_id)
    if submission_id is not None:
        query = query.where(Submission.id == submission_id)
    return [dict(id=s.id, problem_id=c.id, title=c.title, slug=c.slug, verdict=s.verdict, passed_tests=s.passed_tests,
                 total_tests=s.total_tests, execution_time=s.execution_time, memory_usage=s.memory_usage,
                 xp_earned=s.xp_earned, created_at=s.created_at, **({"source_code":s.source_code} if submission_id else {}))
            for s,c in db.execute(query.offset(offset).limit(limit))]
