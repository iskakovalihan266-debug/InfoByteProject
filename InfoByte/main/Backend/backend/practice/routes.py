from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..routes import current_user
from ..schemas import Profile
from ..service import Problem
from . import progress as stats, quiz, repository as repo, schemas as s, service, tutor
from .models import Lesson, PracticeAdmin, Question, Topic

router = APIRouter(prefix="/api/practice", tags=["Python Practice"])
DB = Annotated[Session, Depends(get_db)]
Account = Annotated[Profile, Depends(current_user)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]


@router.get("/access", response_model=s.Access)
def access(db: DB, user: Account):
    return {"is_admin": db.get(PracticeAdmin, user.id) is not None}


@router.get("/topics", response_model=list[s.TopicView])
def topics(db: DB, user: Account):
    return db.scalars(select(Topic).order_by(Topic.order_index)).all()


@router.get("/problems", response_model=s.ProblemPage)
def problems(db: DB, user: Account, topic: int | None = None, difficulty: s.Difficulty | None = None,
             solved: bool | None = None, search: Annotated[str, Query(max_length=120)] = "",
             offset: Offset = 0, limit: Limit = 15):
    return repo.problem_page(db,user.id,offset,limit,topic=topic,difficulty=difficulty,solved=solved,search=search)


@router.get("/problems/{slug}", response_model=s.ProblemDetail)
def problem(slug: str, db: DB, user: Account):
    return repo.problem_detail(db,user.id,slug)


@router.get("/problems/{pid}/hints", response_model=list[str])
def hints(pid: int, db: DB, user: Account):
    return repo.published(db,pid).hints


@router.get("/problems/{pid}/solution", response_model=s.Solution)
def solution(pid: int, db: DB, user: Account):
    return repo.published(db,pid)


@router.post("/run", response_model=s.ExecutionView)
async def run(data: s.Run, db: DB, user: Account):
    return await service.execute(db,user.id,data,"run")


@router.post("/tutor", response_model=s.TutorResponse)
def tutor_help(data: s.TutorRequest, db: DB, user: Account):
    return tutor.explain(db, user.id, data)


@router.post("/submit", response_model=s.ExecutionView)
async def submit(data: s.Code, db: DB, user: Account):
    return await service.execute(db,user.id,data,"submit")


@router.get("/submissions", response_model=list[s.SubmissionRow])
def submissions(db: DB, user: Account, problem_id: int | None = None, limit: Limit = 20, offset: Offset = 0):
    return repo.submissions(db,user.id,limit,offset,problem_id)


@router.get("/submissions/{sid}", response_model=s.SubmissionDetail)
def submission(sid: int, db: DB, user: Account):
    rows = repo.submissions(db,user.id,submission_id=sid)
    if not rows:
        raise Problem(404,"Жіберілім табылмады.")
    return rows[0]


@router.get("/lessons", response_model=list[s.LessonRow])
def lessons(db: DB, user: Account):
    return repo.lessons(db,user.id)


@router.get("/lessons/{lid}", response_model=s.LessonDetail)
def lesson(lid: int, db: DB, user: Account):
    rows = repo.lessons(db,user.id,lid)
    if not rows:
        raise Problem(404,"Сабақ табылмады.")
    return rows[0]


@router.post("/lessons/{lid}/complete", response_model=s.Award)
def complete(lid: int, db: DB, user: Account):
    repo.get(db,Lesson,lid)
    repo.lock_user(db,user.id)
    earned = repo.award(db,user.id,"lesson",lid,5)
    db.commit()
    return {"xp_earned":earned}


@router.get("/daily-challenge", response_model=s.ProblemRow | None)
def daily(db: DB, user: Account):
    return stats.daily(db,user.id)


@router.get("/progress", response_model=s.Progress)
def progress(db: DB, user: Account):
    return stats.progress(db,user.id)


@router.get("/leaderboard", response_model=list[s.Ranking])
def leaderboard(db: DB, user: Account, period: Literal["all","week","month"]="all", offset: Offset=0, limit: Limit=50):
    return stats.leaderboard(db,period,offset,limit)


@router.get("/quiz/questions", response_model=list[s.QuestionView])
def questions(db: DB, user: Account):
    return db.scalars(select(Question).order_by(Question.id)).all()


@router.post("/quiz/check", response_model=s.Key)
def check(data: s.Check, db: DB, user: Account):
    return quiz.check(db,user.id,data)


@router.post("/exam/start", response_model=s.ExamView)
def start(db: DB, user: Account):
    return quiz.start(db,user.id)


@router.get("/exam/history", response_model=list[s.ExamSummary])
def history(db: DB, user: Account):
    return quiz.history(db,user.id)


@router.get("/exam/{eid}", response_model=s.ExamView)
def exam(eid: UUID, db: DB, user: Account):
    return quiz.view(quiz.owned(db,user.id,eid))


@router.post("/exam/{eid}/answer", response_model=s.ExamView)
def answer(eid: UUID, data: s.Answer, db: DB, user: Account):
    return quiz.answer(db,user.id,eid,data)


@router.post("/exam/{eid}/finish", response_model=s.ExamSummary)
def finish(eid: UUID, db: DB, user: Account):
    return quiz.finish_exam(db,user.id,eid)


@router.get("/exam/{eid}/result", response_model=s.ExamResult)
def result(eid: UUID, db: DB, user: Account):
    return quiz.result(db,user.id,eid)
