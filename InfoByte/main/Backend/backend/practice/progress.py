from collections import Counter, defaultdict
from datetime import datetime, time, timedelta, timezone
from hashlib import sha256
from zoneinfo import ZoneInfo

from sqlalchemy import case, func, select

from ..models import User
from . import quiz, repository
from .models import Challenge, Exam, Lesson, Submission, XPEvent, now

ALMATY = ZoneInfo("Asia/Almaty")


def local_day(timestamp):
    return quiz.utc(timestamp).astimezone(ALMATY).date()


def public_name(uid):
    return "Оқушы-" + sha256(uid.bytes).hexdigest()[:12].upper()


def streaks(days, today):
    last = None
    run = longest = 0
    for day in sorted(set(days)):
        run = run+1 if last and day-last == timedelta(days=1) else 1
        longest = max(longest, run)
        last = day
    return (run if last and (today-last).days <= 1 else 0), longest


def progress(db, uid):
    exams = quiz.history(db, uid)
    problems = [repository.row_view(r) for r in db.execute(repository.problem_rows(db, uid))]
    events = db.scalars(select(XPEvent).where(XPEvent.user_id == uid)).all()
    day_counts = Counter(local_day(e.created_at) for e in events if e.event_type=="solve")
    day_counts.update(local_day(e["completed_at"]) for e in exams if e["completed_at"])
    streak, longest = streaks(day_counts, local_day(now()))
    scores = [e["percent"] for e in exams if e["percent"] is not None]
    mastery = defaultdict(lambda: [0,0])
    solved = [p for p in problems if p["solved"]]
    for p in problems:
        mastery[p["topic"]][0] += p["solved"]
        mastery[p["topic"]][1] += 1
    count, accepted = db.execute(select(func.count(Submission.id),
        func.count(case((Submission.verdict == "Accepted", 1)))).where(Submission.user_id==uid)).one()
    return dict(username=public_name(uid), total=len(problems), solved=len(solved), by_difficulty=Counter(p["difficulty"] for p in solved),
                submissions=count, accepted=accepted, acceptance_rate=round(accepted*100/count,1) if count else 0,
                xp=sum(e.xp_amount for e in events), streak=streak, longest_streak=longest,
                completed_lessons=sum(e.event_type=="lesson" for e in events), total_lessons=db.scalar(select(func.count(Lesson.id))),
                average_exam_score=round(sum(scores)/len(scores),1) if scores else None,
                topic_mastery=[dict(title=t,correct=c,total=n) for t,(c,n) in mastery.items()],
                activity={d.isoformat():n for d,n in day_counts.items()}, recent=repository.submissions(db,uid,limit=8),
                exams=exams)


def leaderboard(db, period, offset, limit):
    today = local_day(now())
    start = {"week":today-timedelta(days=today.weekday()), "month":today.replace(day=1), "all":None}[period]
    xp = func.sum(XPEvent.xp_amount)
    solves = func.count(case((XPEvent.event_type == "solve", 1)))
    query = (select(XPEvent.user_id, User.full_name, xp, solves)
             .join(User, User.id == XPEvent.user_id)
             .group_by(XPEvent.user_id, User.full_name))
    if start:
        midnight = datetime.combine(start, time.min, ALMATY).astimezone(timezone.utc)
        query = query.where(XPEvent.created_at >= midnight)
    ranked = db.execute(query.order_by(xp.desc(), solves.desc(), XPEvent.user_id).offset(offset).limit(limit)).all()
    ids = [row.user_id for row in ranked]
    activity = defaultdict(set)
    for uid, created in db.execute(select(XPEvent.user_id, XPEvent.created_at).where(
            XPEvent.user_id.in_(ids), XPEvent.event_type == "solve")):
        activity[uid].add(local_day(created))
    for uid, completed, expires in db.execute(select(Exam.user_id, Exam.completed_at, Exam.expires_at)
                                               .where(Exam.user_id.in_(ids), (Exam.completed_at.is_not(None)) | (Exam.expires_at <= now()))):
        activity[uid].add(local_day(completed or expires))
    return [dict(username=name, xp=points, solved=count, rank=index+1, streak=streaks(activity[uid],today)[0])
            for index,(uid,name,points,count) in enumerate(ranked,offset)]


def daily(db, uid):
    rows = db.execute(repository.problem_rows(db, uid)).all()
    if not rows:
        return None
    return repository.row_view(rows[local_day(now()).toordinal() % len(rows)])
