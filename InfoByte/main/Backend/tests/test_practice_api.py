import asyncio
import json
import os
import secrets
import shutil
import subprocess
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

TEST_ENV = {"DATABASE_URL":"postgresql+psycopg://unused@127.0.0.1:1/InfoByte",
            "JWT_SECRET":"InfoByte-test-JWT-secret-not-for-production-2026"}
with patch.dict(os.environ, TEST_ENV):
    from backend.database import get_db
    from backend.main import app
    from backend.models import Base, User
    from backend.practice import repository
    from backend.practice import pyodide_runner
    from backend.practice.pyodide_runner import execute_test_cases, normalize_output
    from backend.practice.models import Challenge, Exam, Lesson, PracticeAdmin, Question, TestCase as PracticeCase, Topic, XPEvent, now
    from backend.practice.seed import seed
    from backend.practice.service import execute
    from backend.practice.schemas import Code
    from backend.service import Problem


class HostFixture:
    """Stands in for pyodide_host.cjs. Never evaluates the submitted code."""
    def __init__(self, status="OK", error="", mismatch=False):
        self.status, self.error, self.mismatch = status, error, mismatch

    def __call__(self, args, input, **kwargs):
        data=json.loads(input)
        assert set(data)=={"source","inputs"}
        rows=[]
        for stdin in data["inputs"]:
            # Arithmetic oracle only for the first authored challenge.
            answer=str(sum(int(n) for n in stdin.split()))
            if self.mismatch and stdin=="9 -9":
                answer="PRIVATE HIDDEN DIAGNOSTIC"
            rows.append(json.dumps(dict(status=self.status,stdout=answer+"\n",error=self.error,
                                        execution_time=0.016,memory_usage=8192)))
        return subprocess.CompletedProcess(args,0,("\n".join(rows)+"\n").encode(),b"")


class PracticeAPI(unittest.TestCase):
    def setUp(self):
        tmp=self.enterContext(tempfile.TemporaryDirectory())
        self.engine=create_engine("sqlite:///"+str(Path(tmp)/"practice.sqlite"))
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        with Session(self.engine) as db:
            seed(db)
        def database():
            with Session(self.engine) as db:
                yield db
        self.enterContext(patch.dict(app.dependency_overrides,{get_db:database}))
        self.enterContext(patch.dict(os.environ,{"COOKIE_SECURE":"0"}))
        self.client=self.enterContext(TestClient(app))
        self.uid=self.login("student")
        self.url="/api/practice"

    def login(self, name):
        credentials=dict(email=name+"@example.test", password=secrets.token_urlsafe(16))
        r=self.client.post("/api/users",json=dict(**credentials,full_name=name))
        self.assertEqual(r.status_code,201,r.text)
        self.assertEqual(self.client.post("/api/sessions",json=credentials).status_code,201)
        return UUID(r.json()["id"])

    def get(self,path):
        r=self.client.get(self.url+path)
        self.assertEqual(r.status_code,200,r.text)
        return r.json()

    def post(self,path,data=None):
        r=self.client.post(self.url+path,json=data)
        self.assertEqual(r.status_code,200,r.text)
        return r.json()

    def mock_host(self,fixture):
        self.enterContext(patch("backend.practice.pyodide_runner.shutil.which",lambda _:"node"))
        return patch("backend.practice.pyodide_runner.subprocess.run",fixture)

    def test_seed_permissions_catalogue_and_limits(self):
        with Session(self.engine) as db:
            seed(db)
            for model,count in [(Topic,15),(Lesson,15),(Challenge,30),(Question,30),(PracticeCase,241)]:
                self.assertEqual(db.scalar(select(func.count()).select_from(model)),count)
        p=self.get("/problems/sum-of-two-numbers")
        self.assertEqual(len(p["examples"]),3)
        self.assertNotIn("reference_solution",p)
        self.assertNotIn("9 -9",str(p))
        self.assertEqual(self.get("/problems?difficulty=Hard&solved=false")["total"],5)
        self.assertEqual(self.get("/problems?search=Palindrome")["total"],1)
        self.assertEqual(self.client.post(self.url+"/run",json={"problem_id":1,"source_code":"ө"*11000}).status_code,422)
        self.assertEqual(self.client.delete("/api/admin/practice/problems/1").status_code,403)
        self.client.cookies.clear()
        for path in ["/progress","/problems","/quiz/questions","/exam/history","/leaderboard"]:
            self.assertEqual(self.client.get(self.url+path).status_code,401)
        self.assertEqual(self.client.post(self.url+"/submit",json={"source_code":"pass","problem_id":1}).status_code,401)

    def test_run_submit_hidden_cases_and_idempotent_xp(self):
        data={"problem_id":1,"source_code":"print(sum(map(int,input().split())))"}
        with self.mock_host(HostFixture()):
            r=self.post("/run",data)
            self.assertEqual((r["passed_tests"],r["total_tests"],r["xp_earned"]),(3,3,0))
            r=self.post("/run",dict(**data,custom_input="20 5"))
            self.assertEqual(r["cases"][0]["stdout"],"25\n")
            self.assertEqual(self.get("/progress")["submissions"],0)
            key=str(uuid4())
            r=self.post("/submit",dict(**data,request_id=key))
            self.assertEqual((r["verdict"],r["passed_tests"],r["total_tests"],r["xp_earned"]),("Accepted",8,8,10))
            self.assertEqual(len(r["cases"]),3)
            self.assertEqual(self.client.post(self.url+"/submit",json=dict(**data,request_id=key)).status_code,409)
            self.assertEqual(self.post("/submit",data)["xp_earned"],0)
        with self.mock_host(HostFixture(mismatch=True)):
            r=self.post("/submit",dict(data,source_code="print(0)"))
            self.assertEqual((r["verdict"],r["passed_tests"]),("Wrong Answer",7))
            self.assertNotIn("PRIVATE",str(r))
            self.assertNotIn("9 -9",str(r))
        for _ in range(2):
            self.post("/lessons/1/complete")
        p=self.get("/progress")
        self.assertEqual((p["xp"],p["solved"],p["accepted"],p["submissions"],p["streak"],p["completed_lessons"]),(15,1,2,3,1,1))
        self.assertEqual(self.get("/submissions/"+str(r["submission_id"]))["source_code"],"print(0)")
        self.login("other")
        self.assertEqual(self.get("/submissions"),[])
        self.assertEqual(self.client.get(self.url+"/submissions/"+str(r["submission_id"])).status_code,404)

    def test_verdicts_and_outages(self):
        for source,status,verdict in [
            ("while True: pass","Time Limit Exceeded","Time Limit Exceeded"),("if :","Syntax Error","Syntax Error"),
            ("print(1/0)","Runtime Error","Runtime Error"),("x=[0]*10**12","Memory Limit Exceeded","Memory Limit Exceeded")]:
            with self.subTest(verdict=verdict),self.mock_host(HostFixture(status,"diagnostic")):
                self.assertEqual(self.post("/submit",dict(problem_id=1,source_code=source))["verdict"],verdict)
        data=dict(problem_id=1,source_code="pass")
        def crashed(args,**kwargs):
            raise subprocess.CalledProcessError(1,args,b"",b"PRIVATE browser diagnostic")
        with self.mock_host(crashed):
            r=self.client.post(self.url+"/submit",json=data)
            self.assertEqual(r.status_code,503)
            self.assertNotIn("PRIVATE",r.text)
        self.assertEqual(self.get("/submissions")[0]["verdict"],"Internal Error")
        with patch("backend.practice.pyodide_runner.shutil.which",lambda _:None):
            r=self.client.post(self.url+"/run",json=data)
            self.assertEqual(r.status_code,503)
            self.assertIn("Node.js",r.text)
        with self.mock_host(HostFixture()):
            for _ in range(2):
                self.assertTrue(pyodide_runner.SLOTS.acquire(blocking=False))
            try:
                self.assertEqual(self.client.post(self.url+"/run",json=data).status_code,429)
            finally:
                for _ in range(2):
                    pyodide_runner.SLOTS.release()
        self.assertEqual(self.get("/progress")["xp"],0)
        self.assertEqual(normalize_output(" a  b \r\n c \r\n")," a  b\n c")

    def test_exam_scoring_ownership_and_expiry(self):
        exam=self.post("/exam/start")
        eid=exam["id"]
        self.assertEqual(len({q["id"] for q in exam["questions"]}),20)
        self.assertEqual(self.post("/exam/start")["id"],eid)
        self.assertNotIn("correct_option",str(exam))
        self.assertNotIn("explanation",str(exam))
        self.assertTrue(all("correct_option" not in q for q in self.get("/quiz/questions")))
        q=exam["questions"][3]
        with Session(self.engine) as db:
            key=db.get(Question,q["id"]).correct_option
        answer=dict(question_id=q["id"],selected_option=key,marked_for_review=True)
        self.post("/exam/"+eid+"/answer",answer)
        self.assertTrue(self.get("/exam/"+eid)["questions"][3]["marked_for_review"])
        self.assertEqual(self.client.get(self.url+"/exam/"+eid+"/result").status_code,409)
        self.assertEqual(self.client.post(self.url+"/quiz/check",json=dict(question_id=q["id"],selected_option=key)).status_code,409)
        self.post("/exam/"+eid+"/finish")
        r=self.get("/exam/"+eid+"/result")
        self.assertEqual((r["score"],r["incorrect"],r["unanswered"],r["percent"]),(1,19,19,5))
        self.assertEqual(sum(t["correct"] for t in r["topics"]),1)
        self.assertEqual(self.get("/progress")["streak"],1)
        second=self.post("/exam/start")["id"]
        with Session(self.engine) as db:
            db.get(Exam,UUID(second)).expires_at=now()-timedelta(seconds=1)
            db.commit()
        self.assertEqual(self.client.post(self.url+"/exam/"+second+"/answer",json=answer).status_code,409)
        self.assertEqual(self.get("/exam/"+second+"/result")["score"],0)
        self.login("another")
        self.assertEqual(self.client.get(self.url+"/exam/"+eid+"/result").status_code,404)

    def test_period_leaderboards_and_admin_archive(self):
        self.post("/lessons/1/complete")
        other=self.login("learner")
        self.post("/lessons/1/complete")
        with Session(self.engine) as db:
            db.add(XPEvent(user_id=other,event_type="solve",source_id=1,xp_amount=10,created_at=now()-timedelta(days=40)))
            db.add(PracticeAdmin(user_id=other))
            db.commit()
        rows=self.get("/leaderboard")
        self.assertEqual([r["xp"] for r in rows],[15,5])
        self.assertEqual([r["username"] for r in rows], ["learner", "student"])
        self.assertEqual(set(rows[0]),{"rank","username","xp","solved","streak"})
        for period in ["week","month"]:
            self.assertEqual([r["xp"] for r in self.get("/leaderboard?period="+period)],[5,5])
        self.assertEqual(self.client.delete("/api/admin/practice/problems/1").status_code,204)
        self.assertEqual(self.get("/problems")["total"],29)

    def test_admin_workflow_and_edited_seed_content(self):
        base="/api/admin/practice"
        self.assertFalse(self.get("/access")["is_admin"])
        self.assertEqual(self.client.get(base+"/catalog").status_code,403)
        with Session(self.engine) as db:
            db.add(PracticeAdmin(user_id=self.uid))
            db.commit()
        self.assertTrue(self.get("/access")["is_admin"])
        catalog=self.client.get(base+"/catalog").json()
        self.assertEqual(len(catalog["questions"]),30)
        template=self.client.get(base+"/problems/1").json()
        cases=template.pop("cases")
        template.pop("id")
        template.update(slug="new-classroom-problem",is_published=False,title="Сынып есебі")
        pid=self.client.post(base+"/problems",json=template).json()["id"]
        for case in cases:
            case.pop("id")
            self.assertEqual(self.client.post(f"{base}/problems/{pid}/test-cases",json=case).status_code,201)
        template["is_published"]=True
        self.assertEqual(self.client.put(f"{base}/problems/{pid}",json=template).status_code,200)
        self.assertEqual(len(self.get("/problems/new-classroom-problem")["examples"]),3)
        q=self.client.get(base+"/questions/1").json()
        q["question"]="Жаңартылған сұрақ мәтіні"
        self.assertEqual(self.client.put(base+"/questions/1",json=q).status_code,200)
        l=self.client.get(base+"/lessons/1").json()
        l["theory"]="Өңделген теория."
        self.assertEqual(self.client.put(base+"/lessons/1",json=l).status_code,200)
        with Session(self.engine) as db:
            seed(db)
        self.assertEqual(len(self.get("/quiz/questions")),30)
        self.assertEqual(self.get("/lessons/1")["theory"],l["theory"])

    def test_tutor_is_optional_and_only_receives_public_context(self):
        data=dict(problem_id=1,source_code="print(5)",mode="hint")
        with patch.dict(os.environ,{"OPENAI_API_KEY":""}),patch("backend.ai_analysis._client",None):
            self.assertEqual(self.client.post(self.url+"/tutor",json=data).status_code,503)
        with patch("backend.practice.tutor._get_client") as factory:
            method=factory.return_value.with_options.return_value.responses.create
            method.return_value=SimpleNamespace(output_text="Екі енгізілген санды қарастырыңыз.")
            self.assertIn("explanation",self.post("/tutor",data))
            prompt=method.call_args.kwargs["input"]
            self.assertNotIn("reference_solution",prompt)
            self.assertNotIn("9 -9",prompt)
            self.assertFalse(method.call_args.kwargs["store"])
        self.assertEqual(self.get("/progress")["xp"],0)

    def test_expiry_sweeper_and_host_timeout(self):
        from backend.practice.quiz import expire_batch
        from sqlalchemy.orm import sessionmaker
        eid=self.post("/exam/start")["id"]
        with Session(self.engine) as db:
            db.get(Exam,UUID(eid)).expires_at=now()-timedelta(minutes=2)
            db.commit()
        self.assertEqual(expire_batch(sessionmaker(self.engine)),1)
        self.assertEqual(expire_batch(sessionmaker(self.engine)),0)
        self.assertEqual(self.get("/exam/"+eid+"/result")["score"],0)
        def hung(args,**kwargs):
            raise subprocess.TimeoutExpired(args,kwargs.get("timeout"))
        with self.mock_host(hung):
            r=self.client.post(self.url+"/run",json=dict(problem_id=1,source_code="pass",custom_input=""))
            self.assertEqual(r.status_code,503)

    def test_rate_limit_and_output_comparison(self):
        from backend.practice.models import Execution
        with Session(self.engine) as db:
            for _ in range(10):
                db.add(Execution(user_id=self.uid,request_id=uuid4(),problem_id=1,kind="run",active=False))
            db.commit()
        self.assertEqual(self.client.post(self.url+"/run",json=dict(problem_id=1,source_code="pass")).status_code,429)
        self.assertEqual(normalize_output("12  \r\n\n"),normalize_output("12"))
        self.assertNotEqual(normalize_output(" 12"),normalize_output("12"))
        with patch("backend.practice.pyodide_runner.shutil.which",lambda _:"node"), \
             patch("backend.practice.pyodide_runner.subprocess.run",HostFixture(mismatch=True)):
            rows=asyncio.run(execute_test_cases("pass",[("5 7","12",False),("9 -9","0",True),("1 1",None,False)]))
        self.assertEqual([r["verdict"] for r in rows],["Accepted","Wrong Answer","Accepted"])

    def test_interrupted_submission_is_visible_and_reconciled(self):
        from sqlalchemy.orm import sessionmaker
        from backend.practice.models import Execution
        from backend.practice.service import expire_executions, reserve
        with Session(self.engine) as db:
            sid, _, _ = reserve(db, self.uid, Code(problem_id=1, source_code="pass"), "submit")
        self.assertEqual(self.get(f"/submissions/{sid}")["verdict"], "Pending")
        with Session(self.engine) as db:
            db.get(Execution, sid).created_at = now()-timedelta(minutes=4)
            db.commit()
        expire_executions(sessionmaker(self.engine))
        self.assertEqual(self.get(f"/submissions/{sid}")["verdict"], "Internal Error")
        self.assertEqual(self.get("/progress")["xp"], 0)


@unittest.skipUnless(os.getenv("PRACTICE_TEST_POSTGRES")=="1","enable dedicated PostgreSQL test schema")
class ConcurrentXP(unittest.TestCase):
    def test_parallel_submissions(self):
        from dotenv import dotenv_values
        from sqlalchemy.schema import CreateSchema, DropSchema
        url=os.getenv("PRACTICE_TEST_DATABASE_URL") or dotenv_values(Path(__file__).parents[1]/"backend"/".env")["DATABASE_URL"]
        if url.startswith("postgresql://"):
            url=url.replace("postgresql://","postgresql+psycopg://",1)
        engine=create_engine(url)
        self.addCleanup(engine.dispose)
        schema="practice_test_"+uuid4().hex
        with engine.begin() as conn:
            conn.execute(CreateSchema(schema))
        def cleanup():
            with engine.begin() as conn:
                conn.execute(DropSchema(schema,cascade=True))
        self.addCleanup(cleanup)
        isolated=engine.execution_options(schema_translate_map={None:schema})
        Base.metadata.create_all(isolated)
        with Session(isolated) as db:
            seed(db)
            u=User(email="race@example.test",password_hash="test-fixture",full_name="Race")
            db.add(u)
            db.commit()
            uid=u.id
        barrier=threading.Barrier(2)
        async def checked(source,cases):
            await asyncio.sleep(.08)
            return [dict(verdict="Accepted",execution_time=.01,memory_usage=100) for c in cases]
        def submit():
            with Session(isolated) as db:
                data=Code(problem_id=1,source_code="print(sum(map(int,input().split())))")
                barrier.wait(timeout=5)
                try:
                    return asyncio.run(execute(db,uid,data,"submit"))["xp_earned"]
                except Problem as e:
                    self.assertEqual(e.status,409)
                    return 0
        with patch("backend.practice.service.execute_test_cases",checked), ThreadPoolExecutor(2) as workers:
            futures=[workers.submit(submit) for _ in range(2)]
            self.assertEqual(sum(f.result() for f in futures),10)
        with Session(isolated) as db:
            self.assertEqual(db.scalar(select(func.count(XPEvent.id))),1)


FRONTEND=Path(__file__).resolve().parents[2]/"Frontend"


@unittest.skipUnless(shutil.which("node") and (FRONTEND/"node_modules"/"playwright-core").is_dir()
                     and (FRONTEND/"node_modules"/"pyodide").is_dir(), "Node.js and npm packages are required")
class LivePyodide(unittest.TestCase):
    """Runs real Python in Pyodide inside headless Chrome/Edge, exactly like Submit."""
    def test_live_python(self):
        cases=[("print(int(input())+1)","Accepted"),("print(0)","Wrong Answer"),
               ("while True: pass","Time Limit Exceeded"),("if :","Syntax Error"),
               ("print(1/0)","Runtime Error"),("import sys\nprint(5)\nsys.exit()","Accepted")]
        for source, verdict in cases:
            with self.subTest(source=source):
                rows=asyncio.run(execute_test_cases(source,[("4","5",False),("9","10",True)]))
                self.assertEqual(rows[0]["verdict"],verdict)
                self.assertEqual(len(rows),2)
