"""Prepare the cloud database and run one web worker on Render's assigned port."""
import os
from pathlib import Path
import subprocess
import sys


def main():
    backend = Path(__file__).resolve().parent
    os.chdir(backend)
    for name in ("DATABASE_URL", "JWT_SECRET"):
        if not os.environ.get(name, "").strip():
            raise RuntimeError(f"Set {name} in the Render environment settings")
    port = int(os.environ.get("PORT", "10000"))
    if not 1 <= port <= 65535:
        raise ValueError("PORT must be between 1 and 65535")

    # Free services do not have a separate pre-deploy step.
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
    subprocess.run([sys.executable, "-m", "backend.practice.seed"], check=True)
    os.execv(sys.executable, [sys.executable, "-m", "uvicorn", "backend.main:app",
                            "--host", "0.0.0.0", "--port", str(port), "--workers", "1"])


if __name__ == "__main__":
    main()
