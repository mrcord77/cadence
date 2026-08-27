"""Cadence launcher — starts the server and opens the browser.
Double-click this file or use the desktop shortcut to launch Cadence.
No console window shown (.pyw extension).
"""
import subprocess
import sys
import os
import time
import webbrowser
import threading

PORT = int(os.environ.get("CADENCE_PORT", "8877"))
HOST = os.environ.get("CADENCE_HOST", "127.0.0.1")
BROWSER_HOST = "127.0.0.1" if HOST in {"0.0.0.0", ""} else HOST
URL = f"http://{BROWSER_HOST}:{PORT}"
BASE = os.path.dirname(os.path.abspath(__file__))


def start_server():
    os.chdir(BASE)
    subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app:app",
         "--port", str(PORT), "--host", HOST],
        cwd=BASE,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )


def wait_and_open():
    import urllib.request
    for _ in range(60):
        try:
            urllib.request.urlopen(f"{URL}/health", timeout=2)
            webbrowser.open(URL)
            return
        except Exception:
            time.sleep(1)
    webbrowser.open(URL)


if __name__ == "__main__":
    start_server()
    wait_and_open()
