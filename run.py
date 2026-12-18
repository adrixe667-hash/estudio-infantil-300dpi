"""Arranque local en un solo comando: python run.py"""

from __future__ import annotations

import socket
import threading
import time
import webbrowser

import uvicorn


def _find_open_port(preferred: int = 8000) -> int:
    for port in (preferred, 8001, 8010, 8080, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind(("127.0.0.1", port))
                return sock.getsockname()[1]
            except OSError:
                continue
    return preferred


def _open_browser_when_ready(url: str) -> None:
    time.sleep(1.1)
    webbrowser.open(url)


def main() -> None:
    port = _find_open_port(8000)
    url = f"http://127.0.0.1:{port}"
    print(f"\n  Estudio Infantil 300 DPI (100% local)")
    print(f"  Abre en tu navegador: {url}")
    print(f"  Presiona Ctrl+C para cerrar.\n")
    threading.Thread(target=_open_browser_when_ready, args=(url,), daemon=True).start()
    uvicorn.run("app.main:app", host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()