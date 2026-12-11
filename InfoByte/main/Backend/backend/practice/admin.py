from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import get_db
from ..routes import current_user
from ..service import Problem
from . import schemas as s
from .models import Challenge, Lesson, PracticeAdmin, Question, Submission, TestCase, Topic
from .repository import get


def admin(user=Depends(current_user), db=Depends(get_db)):
    if not db.get(PracticeAdmin, user.id):
        raise Problem(403, "Әкімші құқығы қажет.")


router = APIRouter(prefix="/api/admin/practice", tags=["Practice administration"], dependencies=[Depends(admin)])


@router.get("/catalog", response_model=s.AdminCatalog)
def catalog(db: Session = Depends(get_db)):
    def entries(model, label):
        return [dict(id=i, title=t) for i,t in db.execute(select(model.id, label).order_by(model.id))]
    return dict(problems=entries(Challenge, Challenge.title), lessons=entries(Lesson, Lesson.title),
                questions=entries(Question, Question.question),
                verdicts=dict(db.execute(select(Submission.verdict, func.count()).group_by(Submission.verdict)).all()))


@router.get("/problems/{pid}", response_model=s.AdminProblem)
def problem(pid: int, db: Session = Depends(get_db)):
    return get(db, Challenge, pid)


@router.get("/lessons/{lid}", response_model=s.LessonWrite)
def lesson(lid: int, db: Session = Depends(get_db)):
    return get(db, Lesson, lid)


@router.put("/lessons/{lid}", response_model=s.Identifier)
def update_lesson(lid: int, data: s.LessonWrite, db: Session = Depends(get_db)):
    item = get(db, Lesson, lid)
    get(db, Topic, data.topic_id)
    existing = set(db.scalars(select(Challenge.slug).where(Challenge.slug.in_(data.related_slugs))))
    if existing != set(data.related_slugs):
        raise Problem(422, "Байланысты есептердің slug мәнін тексеріңіз.")
    for key,value in data.model_dump().items():
        setattr(item, key, value)
    return write(db,item)


@router.get("/questions/{qid}", response_model=s.QuestionWrite)
def question(qid: int, db: Session = Depends(get_db)):
    return get(db, Question, qid)


@router.post("/questions", response_model=s.Identifier, status_code=201)
def add_question(data: s.QuestionWrite, db: Session = Depends(get_db)):
    item = Question(**data.model_dump())
    db.add(item)
    return write(db,item)


@router.put("/questions/{qid}", response_model=s.Identifier)
def update_question(qid: int, data: s.QuestionWrite, db: Session = Depends(get_db)):
    item = get(db, Question, qid)
    for key,value in data.model_dump().items():
        setattr(item, key, value)
    return write(db,item)


def check_cases(problem):
    visible = sum(not c.is_hidden for c in problem.cases)
    if problem.is_published and (visible != 3 or len(problem.cases)-visible < 5):
        raise Problem(422, "Жариялау үшін 3 ашық және кемінде 5 жасырын сынақ қажет.")


def lock_problem(db, pid):
    item = db.scalar(select(Challenge).where(Challenge.id == pid).with_for_update())
    if item is None:
        raise Problem(404, "Есеп табылмады.")
    return item


def write(db, item):
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise Problem(409, "Бұл мән бұрын қолданылған.") from exc
    return {"id": item.id}


@router.post("/problems", response_model=s.Identifier, status_code=201)
def create(data: s.ProblemWrite, db: Session = Depends(get_db)):
    get(db, Topic, data.topic_id)
    item = Challenge(**data.model_dump(), xp_reward={"Easy":10,"Medium":20,"Hard":30}[data.difficulty])
    check_cases(item)
    db.add(item)
    return write(db, item)


@router.put("/problems/{pid}", response_model=s.Identifier)
def update(pid: int, data: s.ProblemWrite, db: Session = Depends(get_db)):
    item = lock_problem(db, pid)
    get(db, Topic, data.topic_id)
    if data.slug != item.slug:
        raise Problem(422, "Бұрынғы сілтемелер сақталуы үшін slug тұрақты.")
    for key,value in data.model_dump().items():
        setattr(item, key, value)
    item.xp_reward = {"Easy":10,"Medium":20,"Hard":30}[data.difficulty]
    check_cases(item)
    return write(db, item)


@router.delete("/problems/{pid}", status_code=204)
def archive(pid: int, db: Session = Depends(get_db)):
    get(db, Challenge, pid).is_published = False
    db.commit()


@router.post("/problems/{pid}/test-cases", response_model=s.Identifier, status_code=201)
def add_case(pid: int, data: s.CaseWrite, db: Session = Depends(get_db)):
    item = lock_problem(db, pid)
    if len(item.cases) >= 40:
        raise Problem(422, "Бір есепке 40 сынаққа дейін қосылады.")
    case = TestCase(**data.model_dump())
    item.cases.append(case)
    check_cases(item)
    return write(db, case)


@router.put("/test-cases/{cid}", response_model=s.Identifier)
def update_case(cid: int, data: s.CaseWrite, db: Session = Depends(get_db)):
    item = lock_problem(db, get(db, TestCase, cid).problem_id)
    case = db.scalar(select(TestCase).where(TestCase.id == cid).execution_options(populate_existing=True))
    if case is None:
        raise Problem(404, "Сынақ табылмады.")
    for key,value in data.model_dump().items():
        setattr(case, key, value)
    check_cases(item)
    return write(db, case)


@router.delete("/test-cases/{cid}", status_code=204)
def delete_case(cid: int, db: Session = Depends(get_db)):
    case = get(db, TestCase, cid)
    item = lock_problem(db, case.problem_id)
    if case not in item.cases:
        raise Problem(404, "Сынақ табылмады.")
    item.cases.remove(case)
    check_cases(item)
    db.commit()
