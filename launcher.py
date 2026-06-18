"""Frozen-app entry point.

When bundled with PyInstaller this launches the Streamlit server (headless)
and opens the user's default browser. Double-clicking the built executable is
all a non-technical user needs to do.
"""

import os
import sys
import threading
import time
import webbrowser

import streamlit.web.cli as stcli

PORT = "8501"


def _resource(rel: str) -> str:
    """Path to a bundled data file (works both frozen and from source)."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel)


def _open_browser():
    # Give the server a moment to start, then open the app.
    time.sleep(3)
    webbrowser.open(f"http://localhost:{PORT}")


def main():
    print("SEM analyzer 를 시작합니다... 잠시 후 브라우저가 열립니다.")
    print("이 창을 닫으면 프로그램이 종료됩니다.")
    threading.Thread(target=_open_browser, daemon=True).start()
    sys.argv = [
        "streamlit", "run", _resource("app.py"),
        "--server.port", PORT,
        "--server.address", "127.0.0.1",  # loopback only: don't expose on the LAN
        "--server.headless", "true",
        "--global.developmentMode", "false",
        "--browser.gatherUsageStats", "false",
    ]
    sys.exit(stcli.main())


if __name__ == "__main__":
    main()
