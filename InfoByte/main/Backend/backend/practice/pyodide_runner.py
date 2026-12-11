"""Verify stdout privately. Chromium's OS sandbox hosts the Pyodide interpreter."""
import asyncio
import json
import logging
import os
from pathlib import Path
import shutil
import subprocess
import threading

from ..service import Problem

HOST = Path(__file__).with_name("pyodide_host.cjs")
SLOTS = threading.BoundedSemaphore(2)
logger = logging.getLogger(__name__)


def normalize_output(value):
    lines = value.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    return "\n".join(line.rstrip(" \t") for line in lines).rstrip("\n")


def _execute(source, cases):
    node = shutil.which("node")
    if not node:
        raise Problem(503, "Pyodide үшін серверге Node.js орнатыңыз.")
    if not SLOTS.acquire(blocking=False):
        raise Problem(429, "Тексеру орындары бос емес. Сәл кейін қайталаңыз.")
    try:
        environment = {k:v for k,v in os.environ.items() if k.upper() in {
            "PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR", "HOME", "USERPROFILE", "LOCALAPPDATA",
            "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMW6432", "PRACTICE_BROWSER", "LANG"}}
        payload = json.dumps({"source": source, "inputs": [c[0] for c in cases]}).encode()
        child = subprocess.run([node, str(HOST)], input=payload, capture_output=True, env=environment,
                               cwd=HOST.parent, timeout=120, check=True,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        rows = [json.loads(line) for line in child.stdout.splitlines()]
        results = []
        for row, (stdin, expected, _) in zip(rows, cases, strict=True):
            status = row["status"]
            if status == "OK":
                status = ("Accepted" if expected is None or normalize_output(row["stdout"]) == normalize_output(expected)
                          else "Wrong Answer")
            results.append(dict(verdict=status, stdout=row["stdout"], error=row["error"], input_data=stdin,
                                expected_output=expected, execution_time=row["execution_time"], memory_usage=row["memory_usage"]))
        return results
    except subprocess.CalledProcessError as exc:
        # Diagnostics stay in the server log: they may mention private test input.
        logger.error("Pyodide host failed: %s", exc.stderr.decode(errors="replace")[:1000])
        raise Problem(503, "Pyodide тексерушісін іске қосу мүмкін болмады. Сервердегі Chrome/Edge және npm пакеттерін тексеріңіз.") from exc
    except (OSError, subprocess.SubprocessError, ValueError, KeyError) as exc:
        logger.exception("Pyodide host failed")
        raise Problem(503, "Pyodide тексерушісін іске қосу мүмкін болмады. Сервердегі Chrome/Edge және npm пакеттерін тексеріңіз.") from exc
    finally:
        SLOTS.release()


async def execute_test_cases(source, cases):
    return await asyncio.to_thread(_execute, source, cases)
