"""Lanzador de escritorio nativo (pywebview + FastAPI local) para Benchline Monitor."""

from __future__ import annotations

import argparse
import os
import socket
import sys
import threading
import time
import urllib.request

import uvicorn

from geomoni import __version__
from geomoni.api.server import create_app
from geomoni.config import APP_NAME, DEFAULT_PORT, static_dir


def _pick_port(preferred: int) -> int:
    for port in range(preferred, preferred + 30):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    return preferred


def _wait_health(port: int, timeout_s: float = 15.0) -> bool:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    t0 = time.time()
    url = f"http://127.0.0.1:{port}/api/health"
    while time.time() - t0 < timeout_s:
        try:
            with opener.open(url, timeout=1.5) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            time.sleep(0.15)
    return False


def main(argv: list[str] | None = None) -> int:
    has_console = sys.stdout is not None and sys.stderr is not None and hasattr(sys.stderr, "isatty")
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    parser = argparse.ArgumentParser(description=f"{APP_NAME} v{__version__}")
    parser.add_argument("--port", type=int, default=int(os.environ.get("MONITOR_PORT", DEFAULT_PORT)))
    parser.add_argument("--no-window", action="store_true")
    args = parser.parse_args(argv)

    port = _pick_port(args.port)
    app = create_app()
    config = uvicorn.Config(
        app, host="127.0.0.1", port=port, log_level="warning",
        log_config=uvicorn.config.LOGGING_CONFIG if has_console else None,
    )
    server = uvicorn.Server(config)

    if args.no_window:
        print(f"{APP_NAME} v{__version__} listening on http://127.0.0.1:{port}", flush=True)
        server.run()
        return 0

    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    _wait_health(port)

    try:
        import webview

        icon_path = static_dir() / "assets" / "monitor_app.ico"
        win = webview.create_window(
            f"{APP_NAME} v{__version__}",
            f"http://127.0.0.1:{port}",
            width=1420,
            height=890,
            min_size=(1060, 680),
        )
        start_kwargs = {}
        if sys.platform == "win32" and icon_path.exists():
            start_kwargs["icon"] = str(icon_path)
        try:
            webview.start(**start_kwargs)
        except TypeError:
            webview.start()
        _ = win
    except Exception:
        import webbrowser

        webbrowser.open(f"http://127.0.0.1:{port}")
        t.join()
    finally:
        server.should_exit = True
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
