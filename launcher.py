import os
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path
from streamlit.web import cli as stcli


def _resource_path(rel_path: str) -> str:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return str(base / rel_path)


def _find_free_port(start_port: int = 8501) -> int:
    for port in range(start_port, start_port + 50):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    return start_port


def _open_browser_later(url: str, delay: float = 2.0) -> None:
    time.sleep(delay)
    webbrowser.open(url)


def main() -> None:
    port = _find_free_port(8501)
    url = f"http://localhost:{port}"
    entry_script = _resource_path("app.py")

    threading.Thread(target=_open_browser_later, args=(url, 2.0), daemon=True).start()

    sys.argv = [
        "streamlit",
        "run",
        entry_script,
        f"--server.port={port}",
        "--server.address=127.0.0.1",
        "--server.headless=false",
        "--browser.gatherUsageStats=false",
        "--global.developmentMode=false",
    ]
    sys.exit(stcli.main())


if __name__ == "__main__":
    main()