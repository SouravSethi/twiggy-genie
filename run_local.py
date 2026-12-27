"""Start the full local demo from the project root using Python 3.12."""

import hashlib
import os
from pathlib import Path
import subprocess
import sys
import threading
import webbrowser
import time
import urllib.request

ROOT = Path(__file__).resolve().parent
ENV = ROOT / ".venv"
PYTHON = ENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def run(*cmd):
    subprocess.run([str(part) for part in cmd], cwd=ROOT, check=True)


def setup():
    if sys.version_info[:2] != (3, 12):
        raise SystemExit("Install Python 3.12, restart VS Code and run again.")
    if not PYTHON.exists():
        print("Creating .venv ...", flush=True)
        run(sys.executable, "-m", "venv", ENV)
    stamp = ENV / ".twiggy-installed"
    digest = hashlib.sha256((ROOT / "requirements.txt").read_bytes()).hexdigest()
    if not stamp.exists() or stamp.read_text() != digest:
        run(PYTHON, "-m", "pip", "install", "-r", "requirements.txt")
        stamp.write_text(digest)
    if not (ROOT / ".env").exists():
        run(PYTHON, "configure.py")
    if not (ROOT / "frontend/dist/index.html").exists():
        raise SystemExit(
            "Build the UI first. In frontend run npm ci and npm run build."
        )
    run(PYTHON, __file__, "--serve")


def serve():
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    if not os.getenv("DATABASE_URL", "").startswith("sqlite:///"):
        raise SystemExit(
            "Local launcher expects a SQLite DATABASE_URL. See README for PostgreSQL."
        )
    run(sys.executable, "-m", "alembic", "upgrade", "head")
    run(sys.executable, "-m", "app.seed")
    import uvicorn

    port = int(os.getenv("TWIGGY_LOCAL_PORT", "8000"))
    url = f"http://127.0.0.1:{port}"

    def launch():
        for _ in range(90):
            try:
                with urllib.request.urlopen(url + "/health", timeout=1) as r:
                    if r.status == 200:
                        webbrowser.open(url)
                        return
            except OSError:
                time.sleep(1)

    print(f"Opening {url} when ready. Press Ctrl+C to stop.", flush=True)
    if not os.getenv("TWIGGY_NO_BROWSER"):
        threading.Thread(target=launch, daemon=True).start()
    uvicorn.run("app.main:app", host="127.0.0.1", port=port)


if __name__ == "__main__":
    os.chdir(ROOT)
    try:
        if "--serve" in sys.argv:
            serve()
        else:
            setup()
    except KeyboardInterrupt:
        pass
    except subprocess.CalledProcessError as error:
        raise SystemExit(error.returncode)
