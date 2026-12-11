import asyncio
from datetime import timedelta

from sqlalchemy import select, update

from ..service import Problem
from .pyodide_runner import execute_test_cases
from .models import Execution, Submission, now
from .repository import award, lock_user, published
from .quiz import utc


def reserve(db, uid, data, kind):
    lock_user(db, uid)
    problem = published(db, data.problem_id)
    duplicate = db.scalar(select(Execution).where(Execution.user_id == uid, Execution.request_id == data.request_id))
    if duplicate:
        raise Problem(409, "Бұл сұрау бұрын қабылданған. Жіберілім тарихын қараңыз.")
    t = now()
    recent = db.scalars(select(Execution).where(Execution.user_id == uid,
                        Execution.created_at >= t-timedelta(minutes=3))).all()
    if any(r.active for r in recent):
        raise Problem(409, "Алдыңғы код әлі тексеріліп жатыр.")
    if sum(utc(r.created_at) >= t-timedelta(minutes=1) for r in recent) >= 10:
        raise Problem(429, "Минутына 10 тексеруге дейін рұқсат.")
    custom = getattr(data, "custom_input", None)
    cases = ([(custom, None, False)] if custom is not None else
             [(c.input_data, c.expected_output, c.is_hidden) for c in problem.cases if kind == "submit" or not c.is_hidden])
    if not cases or (kind == "submit" and not any(hidden for _,_,hidden in cases)):
        raise Problem(409, "Есептің тексеру жинағы дайын емес.")
    execution = Execution(request_id=data.request_id, user_id=uid, problem_id=problem.id, kind=kind)
    db.add(execution)
    db.flush()
    execution_id, reward = execution.id, problem.xp_reward
    if kind == "submit":
        db.add(Submission(id=execution_id, user_id=uid, problem_id=problem.id, source_code=data.source_code,
                          verdict="Pending", passed_tests=0, total_tests=len(cases), execution_time=0,
                          memory_usage=0, xp_earned=0))
    db.commit()
    return execution_id, reward, cases


def expire_executions(factory):
    with factory() as db:
        stale = select(Execution.id).where(Execution.active.is_(True),
                                         Execution.created_at < now()-timedelta(minutes=3))
        db.execute(update(Submission).where(Submission.id.in_(stale),
                   Submission.verdict.in_(["Pending", "Processing"])).values(verdict="Internal Error"))
        db.execute(update(Execution).where(Execution.id.in_(stale)).values(active=False))
        db.commit()


async def execute(db, uid, data, kind):
    execution_id, reward, cases = reserve(db, uid, data, kind)
    if kind == "submit":
        db.get(Submission, execution_id).verdict = "Processing"
        db.commit()
    failure = None
    try:
        results = await execute_test_cases(data.source_code, cases)
        verdict = next((r["verdict"] for r in results if r["verdict"] != "Accepted"), "Accepted")
    except Problem as exc:
        results, verdict, failure = [], "Internal Error", exc
    except asyncio.CancelledError as exc:
        results, verdict, failure = [], "Internal Error", exc
    passed = sum(r["verdict"] == "Accepted" for r in results)
    time_used = max((r["execution_time"] for r in results), default=0)
    memory = max((r["memory_usage"] for r in results), default=0)
    earned = 0
    lock_user(db, uid)
    db.get(Execution, execution_id).active = False
    if kind == "submit":
        if verdict == "Accepted":
            earned = award(db, uid, "solve", data.problem_id, reward)
        submission = db.get(Submission, execution_id)
        submission.verdict = verdict
        submission.passed_tests = passed
        submission.execution_time = time_used
        submission.memory_usage = memory
        submission.xp_earned = earned
    db.commit()
    if failure:
        raise failure
    return dict(verdict=verdict, passed_tests=passed, total_tests=len(cases), execution_time=time_used,
                memory_usage=memory, xp_earned=earned, submission_id=execution_id if kind=="submit" else None,
                cases=[r for r,(_,_,hidden) in zip(results,cases) if not hidden])
