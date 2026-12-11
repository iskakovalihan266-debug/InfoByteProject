"""Run after alembic upgrade head. Existing authored content is preserved."""
from sqlalchemy import select, text

from ..database import SessionLocal
from .lesson_bank import LESSONS
from .models import Challenge, Lesson, Question, TestCase, Topic
from .problem_bank import PROBLEMS
from .question_bank import QUESTIONS


def seed(db):
    if db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(74286011)"))
    topics = []
    for index, (slug, title, theory, syntax, examples, mistake, rule, related) in enumerate(LESSONS, 1):
        topic = db.scalar(select(Topic).where(Topic.slug == slug))
        if topic is None:
            topic = Topic(slug=slug, title=title, order_index=index)
            db.add(topic)
            db.flush()
        topics.append(topic)
        if not db.scalar(select(Lesson.id).where(Lesson.topic_id == topic.id)):
            db.add(Lesson(topic_id=topic.id, title=title, theory=theory, syntax=syntax,
                          examples=[dict(code=c, output=o, explanation=e) for c,o,e in examples],
                          mistake=mistake, exam_rule=rule, related_slugs=[PROBLEMS[i-1].slug for i in related]))
    for i, spec in enumerate(PROBLEMS):
        if db.scalar(select(Challenge.id).where(Challenge.slug == spec.slug)):
            continue
        level = 0 if i < 15 else 1 if i < 25 else 2
        challenge = Challenge(topic_id=topics[spec.topic-1].id, slug=spec.slug, title=spec.title,
            title_en=spec.title_en, description=spec.description, difficulty=("Easy","Medium","Hard")[level],
            input_format=spec.input_format, output_format=spec.output_format, constraints=spec.constraints,
            starter_code=spec.read + "\n\n# Шешіміңізді жазыңыз\n", reference_solution=spec.read+"\n"+spec.solve,
            solution_explanation=spec.explanation, time_complexity=spec.time, space_complexity=spec.space,
            hints=list(spec.hints), xp_reward=10*(level+1), is_published=True)
        challenge.cases = [TestCase(input_data=v, expected_output=o, is_hidden=j>=3,
                                    explanation=spec.examples[j] if j<3 else "")
                           for j,(v,o) in enumerate(spec.fixtures)]
        db.add(challenge)
    for i,(topic,q,code,options,key,explanation) in enumerate(QUESTIONS):
        seed_key = f"unt-{i+1:02}"
        if db.scalar(select(Question.id).where(Question.seed_key == seed_key)):
            continue
        existing = db.scalar(select(Question).where(Question.seed_key.is_(None),
                             Question.code_snippet == code, Question.question == q))
        if existing:
            existing.seed_key = seed_key
        else:
            db.add(Question(seed_key=seed_key, topic=topic, question=q, code_snippet=code, options=options,
                            correct_option=key, explanation=explanation,
                            difficulty="Easy" if i<10 else "Medium" if i<25 else "Hard"))
    db.commit()


if __name__ == "__main__":
    with SessionLocal() as session:
        seed(session)
    print("Python Practice catalogue is ready.")
