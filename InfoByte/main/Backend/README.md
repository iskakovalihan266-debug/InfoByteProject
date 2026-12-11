# InfoByte backend

## Render Free deployment

The repository root (the folder containing `InfoByte`) contains `render.yaml`.
It builds `InfoByte/Dockerfile` with Python, Node.js, Chromium, and the local
Monaco/Pyodide assets. The container runs as a non-root user and preserves the
Chromium sandbox. No API key is required for Python Practice.

1. Push the project to a private GitHub repository, excluding `.env`, local
   environments, `node_modules`, and `InfoByte/tmp` using the root `.gitignore`.
2. Create a Neon Free PostgreSQL project and a database named **InfoByte**
   (case-sensitive). Both the application and migrations require this name.
   Copy its direct connection string with TLS enabled into Render's
   `DATABASE_URL` secret. Do not commit the connection string.
3. In Render, create a Blueprint from that repository and select `render.yaml`.
   The configuration explicitly selects the Free web service, generates
   `JWT_SECRET`, and enables secure cookies. It does not provision a paid database.
4. Deploy. Startup applies migrations, seeds the practice catalogue, and binds
   Uvicorn to `0.0.0.0:$PORT`. An empty cloud database creates a new installation;
   existing local accounts and progress are not copied automatically.
5. Open the HTTPS `onrender.com` URL shown by Render. Verify registration, login,
   library access, browser Run, and server Submit. A healthy home page alone does
   not prove that Chromium's sandbox works in the hosting environment.

Render Free has resource limits and sleeps when idle. Chromium sandbox support
and memory availability must be verified on the deployed service. If Submit
cannot launch Chromium, inspect the private Render logs; do not disable the
sandbox to work around a hosting restriction. Such a failure needs a compatible
execution host before Python Practice can be considered fully deployed.

Local filesystem changes disappear on redeploy/restart on the free service.
Keep books and their metadata in the repository and user data in PostgreSQL.
AI explanations are optional: add `OPENAI_API_KEY` only if desired; AI API usage
is billed separately and is not included in free hosting.

References: https://render.com/docs/docker,
https://render.com/docs/blueprint-spec, https://render.com/docs/free.

## Local setup on Windows

Use Python 3.11 or newer and open PowerShell in `InfoByte/main/Backend`. Set `DATABASE_URL` in `backend/.env` to the connection URL for your existing `InfoByte` PostgreSQL database.

Generate a signing key once for this installation. HS256 requires a key at least 32 bytes long. This command generates it from 32 bytes of cryptographically secure randomness.

```powershell
py -3 -c "import secrets; print('JWT_SECRET=' + secrets.token_urlsafe(32))"
```

If the `py` launcher is unavailable, use `python` instead. If the project virtual environment already exists, you can use `..\..\.venv\Scripts\python.exe` in place of `py -3`. Paste the generated `JWT_SECRET=...` line into `backend/.env`, which Git ignores. You can also supply `JWT_SECRET` through the process environment. Keep the same key across restarts and share it with every backend worker. Keep the value private.

```powershell
.\start.bat
```

The launcher uses `InfoByte/.venv`, rebuilds it when its Python interpreter is missing or too old, installs missing dependencies, applies migrations, and starts the app at `http://127.0.0.1:8011/`. A working system installation of Python 3.11 or newer is required. For HTTPS deployments, set `COOKIE_SECURE=1`.

## AI explanations (optional)

The test review automatically asks OpenAI (default model `gpt-5.5`) for a short Kazakh explanation when the displayed question is wrong or unanswered. The mistakes page (`Қателер дәптері`) also has an "AI-мен толық талдау" button. Put your OpenAI API key in `backend/.env` as `OPENAI_API_KEY=...`, then restart the app. To use another model, add `OPENAI_MODEL=...` to the same file. If the key is empty, the page shows a message saying AI is not configured and the rest of the site works as usual. The key stays on the server; the browser only calls `POST /api/mistakes/ai-analysis`. Each request is billed to the key's account. Answers are cached in memory per question until restart.

## Adding books

Put a PDF file in `main/Frontend/books` and restart the backend. On startup, the
backend adds every unregistered PDF to `books/catalog.json`; existing catalog
metadata is never overwritten. A generated entry uses the PDF filename as its
title, so edit that entry if you want to add the subject, grade, publisher, year,
or authors.

PDFs with selectable text can be searched immediately. A scanned image-only PDF
also needs an OCR sidecar generated with `build_book_index.py` before its book
content can appear in search results.

## Sessions and upgrades

Users with cookies issued before the JWT update must sign in again. Changing `JWT_SECRET` also requires all users to sign in again.

The existing `infobyte_session` cookie carries the signed JWT. A normal login uses a browser-session cookie with an eight-hour token lifetime. “Remember me” makes the cookie and token valid for seven days. Each login has its own database session. Logging out revokes that session immediately, including copies of its token, and other logins stay active.

## Backend tests

From the same directory, run the API tests using the project environment. The tests generate a temporary signing key and use an in-memory database.

```powershell
..\..\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
..\..\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## Python Practice

Басты мәзірдегі **Python Practice** сілтемесі `/practice/` оқу кабинетіне апарады. Оқушы қолданыстағы InfoByte аккаунтымен кіреді. Бөлімде 15 қазақша сабақ, 30 алгоритмдік есеп және ҰБТ тақырыптарына арналған 30 авторлық тест сұрағы бар. InfoByte жаттығу сынағында 20 сұраққа 30 минут беріледі.

### Іске қосу

Windows жүйесінде PostgreSQL, Python 3.11+ және Node.js 18+ / npm қажет. Осы көшірмеде дайын Python 3.12 portable runtime және орнатылған Python пакеттері де қолданылады. Алғаш орнатқанда `backend/.env.example` ішіндегі қажетті параметрлерді жергілікті `backend/.env` файлына қосыңыз. Бұрыннан жұмыс істейтін аккаунттар үшін осы орнатымның `DATABASE_URL` және `JWT_SECRET` мәндерін сақтаңыз.

`InfoByte/main/Backend` қалтасынан іске қосыңыз.

```powershell
.\start.bat
```

Launcher қажет болса Monaco, Pyodide және playwright-core npm пакеттерін орнатады, Alembic миграцияларын қолданады, оқу банкін толтырады және FastAPI серверін қосады. Frontend пен API бір порттан беріледі. [Python Practice бетін ашу](http://127.0.0.1:8011/practice/).

Егер 8011 порты бос болмаса, сол PowerShell терезесінде басқа портты таңдаңыз.

```powershell
$env:INFOBYTE_PORT = "8013"
.\start.bat
```

Жұмыс істейтін Python ортасымен қадамдарды жеке орындауға болады.

```powershell
$python = "..\..\.venv\Scripts\python.exe"
& $python -m pip install -r requirements.txt
npm.cmd --prefix ..\Frontend ci --ignore-scripts
& $python -m alembic upgrade head
& $python -m backend.practice.seed
& $python -m uvicorn backend.main:app --host 127.0.0.1 --port 8011
```

### Кодты тексеру (Pyodide)

Python кодын [Pyodide](https://pyodide.org/) (WebAssembly-ге жинақталған CPython) орындайды. API кілті, сыртқы сервис немесе ақылы жазылым қажет емес. Барлық файл `Frontend/node_modules/pyodide` ішінен жергілікті беріледі.

| Батырма | Қайда орындалады | Не тексереді |
| --- | --- | --- |
| **Run Code** | Оқушының браузерінде, оқшауланған iframe + Web Worker ішінде | Үш ашық сынақ немесе жеке енгізу. XP берілмейді, тарихқа жазылмайды. |
| **Submit** | Серверде: `pyodide_runner.py` → `node pyodide_host.cjs` → headless Chrome/Edge (OS sandbox) | Ашық және жасырын сынақтардың бәрі. Нәтиже базаға жазылады, Accepted болса XP беріледі. |

Submit үшін серверде Node.js 18+ және Google Chrome немесе Microsoft Edge болуы керек (Windows-та Edge әрқашан бар). Басқа жолдағы браузерді `backend/.env` ішіндегі `PRACTICE_BROWSER` параметріне толық жолмен беруге болады. Бірінші есепте `5 7` жеке енгізуімен қосындыны есептейтін бағдарлама `12` шығаруы тиіс.

Вердиктер: Accepted, Wrong Answer, Time Limit Exceeded (2 секунд), Memory Limit Exceeded, Syntax Error, Runtime Error. `exit()` / `sys.exit()` қалыпты аяқталу ретінде қабылданады. Бір тексеру ішінде интерпретатор бір рет жүктеледі, әр сынақ таза глобалдармен және жаңа stdin-мен орындалады. Уақыт шегінен асқан немесе құлаған интерпретатор жойылып, қалған сынақтар үшін қайта жасалады.

### Архитектура және деректер

| Орналасуы | Міндеті |
| --- | --- |
| `backend/practice/models.py`, `schemas.py` | Қолданыстағы SQLAlchemy Base, users UUID, сыртқы кілттер, бірегей сыйлықтар және сыртқа көрінетін Pydantic схемалары. |
| `routes.py`, `repository.py`, `service.py` | Cookie арқылы кіру, оқу банкі, әрекеттерді тіркеу және оқушыға тиесілі жіберілімдер. |
| `pyodide_runner.py`, `pyodide_host.cjs` | Submit тексерушісі: Node.js арқылы headless Chrome/Edge ішінде Pyodide іске қосады және stdout-ты күтілетін жауаппен салыстырады. |
| `tutor.py` | Қосымша AI көмекшісі InfoByte OpenAI клиентін қайта пайдаланады. |
| `../Frontend/practice/runner.js`, `py-worker.js` | Pyodide sandbox: браузердегі Run және серверлік Submit бір кодты қолданады. |
| `quiz.py`, `progress.py` | Сынақтың жеке сұрақ көшірмелері, серверлік мерзім, тақырыптық нәтиже, XP, күнтізбе және кезеңдік рейтинг. |
| `admin.py` | Рөлмен қорғалған материал, ашық және жасырын сынақ, сабақ және сұрақ редакциясы. |
| `problem_bank.py`, `lesson_bank.py`, `question_bank.py`, `seed.py` | Бастапқы авторлық материалдар және қайталап орындалатын seed. |
| `../Frontend/practice/` | Оқу кабинеті, есеп редакторы, ҰБТ жаттығуы, емтихан, әкімші интерфейсі және ортақ Kazakh UI. |
| `../Frontend/package.json`, `package-lock.json` | Бекітілген Monaco, Pyodide және playwright-core нұсқалары. |

`c74102ab9e35` миграциясы практикаға арналған 11 кестені қосады. `d3284e12fa70` бастапқы тест сұрақтарына тұрақты кілт және мерзімі өткен сынақтарды табу индексін қосады. Seed бір транзакцияда орындалады және PostgreSQL-де қатар іске қосылған seed процестерін кезекке қояды. Бастапқы жинақта 15 Easy, 10 Medium, 5 Hard есеп, 90 ашық және 151 жасырын сынақ, 60 кеңес және 30 эталон шешім бар.

Easy, Medium, Hard есептерін алғаш шешкенде тиісінше 10, 20, 30 XP, сабақты алғаш аяқтағанда 5 XP беріледі. Жіберілім және XP бір транзакциямен сақталады. Ағымдағы серияны алғаш шешілген есеп немесе аяқталған сынақ ұзартады. Күн, дүйсенбіден басталатын апта және ай шекаралары `Asia/Almaty` бойынша есептеледі. Рейтингке сол кезеңде XP жинаған оқушылар кіреді. Әр аккаунтқа жеке, тұрақты рейтинг аты беріледі. Оны «Менің нәтижем» бетінен көруге болады. Есептің қабылдау пайызы бес жіберілім жиналғанда ашылады.

Емтихан басталғанда сервер сұрақтардың ретін, мәтінін, нұсқаларын және жауап кілтін сақтайды. Жауап пен қайта қарау белгісі әр өзгерісте базаға жазылады. Бетті қайта ашқанда белсенді сынақ жалғасады. Сервер мерзім өткен сәттен бастап жауаптарды қабылдауды тоқтатады. Фондық тексеру жабылып қалған браузерлердің сынақтарын да аяқтайды. Сервер қайта іске қосылса, аяқталу уақыты ретінде сақталған deadline қолданылады.

### Материалдарды басқару

Дерекқор әкімшісі практика редакторы рөлін нақты InfoByte аккаунтының UUID мәніне тағайындайды. Мына параметрленген SQL-де `:user_id` орнына сол аккаунттың UUID мәнін байлаңыз.

```sql
INSERT INTO practice_admins (user_id) VALUES (:user_id)
ON CONFLICT (user_id) DO NOTHING;
```

Редакторға Python Practice ішінде **Басқару** мәзірі ашылады. Сол жерден немесе FastAPI-дің `/docs` интерфейсінен мына әрекеттерді орындауға болады.

1. **Есеп қосу.** «Есептер → Жаңа жазба» арқылы тақырыпты, екі атауды, тұрақты slug, шартты, форматтарды, кодты, күрделілік пен кеңестерді толтырыңыз. Алдымен жоба ретінде сақтаңыз.
2. **Сынақтарды қосу.** Есептің «Тексеру жинағы» бөлімінде stdin, күтілетін stdout, түсіндірме және жасырындық белгісін енгізіңіз. Жариялау үшін дәл үш ашық және кемінде бес жасырын сынақ қажет. Жарияланған есепті жасыру жіберілім тарихын сақтайды.
3. **Сабақ өңдеу.** Теорияны, синтаксисті, нақты нәтижелері бар екі мысалды, ҰБТ ережесін және байланысты есептердің slug мәндерін өзгертіңіз.
4. **ҰБТ сұрағын қосу.** «ҰБТ сұрақтары → Жаңа жазба» арқылы төрт бөлек нұсқа, бір жауап кілті, тақырып, деңгей және түсіндірме беріңіз. Бұрын басталған емтихан өзінің сақталған көшірмесін пайдаланады.

Кодпен таратылатын жаңа материалды тиісті `*_bank.py` файлына қосып, seed және контент тесттерін іске қосыңыз. Қазіргі сұрақтарды тұрақты seed кілтімен байланыстыру үшін бастапқы сұрақтардың ретін сақтаңыз.

### Орындау қауіпсіздігі

Submit кезінде оқушы коды серверден сыртқа шықпайды. Код тек дерек ретінде headless браузерге беріледі және `sandbox="allow-scripts"` iframe ішіндегі Web Worker-де орындалады. Content-Security-Policy желіге қосылуды толық тыйады, браузер контексі сыртқы сұрауларды және WebSocket-терді үзеді. Күтілетін жауаптар тек backend-те салыстырылады. Жол соңындағы бос орындар мен newline айырмасы ескерілмейді, ал жол басындағы және мәтін ішіндегі бос орындар сақталады. Жасырын сынақтың stdout, stderr, кірісі мен эталон жауабы оқушыға қайтарылмайды. Браузер диагностикасы тек сервер логына жазылады.

Орындау шектері — бастапқы кодқа 20 KiB, енгізуге 16 KiB, шығысқа 64 KiB, бір сынаққа 2 секунд, WebAssembly жадына 128 MiB. Серверде бір уақытта екі Submit тексерісі жүреді, қалғаны HTTP 429 алады. Бір оқушыға бір белсенді орындау және минутына 10 сұрау беріледі. Қайталап жіберілген request ID анықталады.

AI көмекшісі редактордағы арнайы батырмамен қосылады. Ол оқушы таңдаған код пен ашық қате хабарламасын OpenAI-ға жібереді. `OPENAI_API_KEY` және `OPENAI_MODEL` бұрынғы InfoByte параметрлерінен оқылады. Баға, XP және Accepted шешімі тек серверлік Pyodide тексерісінен есептеледі.

### Тексеру

Қалыпты әзірлеу ортасында `InfoByte/main/Backend` ішінен орындаңыз.

```powershell
$python = "..\..\.venv\Scripts\python.exe"
& $python -m unittest tests.test_practice_api tests.test_practice_content tests.test_auth tests.test_reading tests.test_ai_analysis
npm.cmd --prefix ..\Frontend ci --ignore-scripts
npm.cmd --prefix ..\Frontend run test:practice
```

Браузер тесті уақытша SQLite базасымен жеке FastAPI серверін және headless Chrome іске қосады. Windows-та Chrome басқа жерде тұрса, `PRACTICE_BROWSER` айнымалысына орындалатын файл жолын беріңіз. `PRACTICE_TEST_PYTHON` тест backend-інің Python интерпретаторын таңдайды.

Қатар жіберілімді нақты PostgreSQL-де тексеру үшін схема жасауға құқығы бар сынақ қосылымын қолданыңыз. Тест кездейсоқ жаңа схеманы пайдаланып, соңында сол уақытша схеманы тазалайды. `PRACTICE_TEST_DATABASE_URL` берілмесе, жоба конфигурациясындағы қосылым алынады.

```powershell
$env:PRACTICE_TEST_POSTGRES = "1"
& $python -m unittest tests.test_practice_api.ConcurrentXP
```

`LivePyodide` тесті Node.js және npm пакеттері орнатылған кезде өздігінен іске қосылады. Ол нақты headless Chrome/Edge ішінде Pyodide арқылы бағдарламаларды орындап, Accepted, Wrong Answer, уақыт шегі, синтаксис пен орындалу қатесін тексереді. Қалған API тесттері `pyodide_host.cjs` орнына тестілік жауаптарды пайдаланады. Репозиторийдегі эталон шешімдер мен сабақ мысалдарын тексеретін offline тесттер тек авторлық тұрақты кодты орындайды.
