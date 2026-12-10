"""Run the desktop child process or the standalone capability probe."""

from __future__ import annotations

import argparse
import json
import logging
import os
import select
import socket
import sys
from threading import Thread
from time import sleep

import uvicorn

from hodos.api.app import create_app
from hodos.core.capabilities import collect_capabilities
from hodos.core.config import LOOPBACK, EngineSettings
from hodos.core.logging import configure_logging

LOGGER = logging.getLogger(__name__)
STARTUP_LIMIT = 4096


class DesktopServer(uvicorn.Server):
    async def startup(self, sockets: list[socket.socket] | None = None) -> None:
        await super().startup(sockets=sockets)
        if self.started and sockets:
            print(json.dumps({"port": sockets[0].getsockname()[1]}), flush=True)


def wait_for_parent() -> None:
    """Wait for the lifetime pipe to close without holding a pending stdin read."""
    descriptor = sys.stdin.fileno()
    if sys.platform == "win32":
        import ctypes
        import msvcrt
        from ctypes import wintypes

        peek = ctypes.WinDLL("kernel32", use_last_error=True).PeekNamedPipe
        peek.argtypes = [
            wintypes.HANDLE,
            wintypes.LPVOID,
            wintypes.DWORD,
            ctypes.POINTER(wintypes.DWORD),
            ctypes.POINTER(wintypes.DWORD),
            ctypes.POINTER(wintypes.DWORD),
        ]
        peek.restype = wintypes.BOOL
        handle = msvcrt.get_osfhandle(descriptor)
        available = wintypes.DWORD()
        # A blocking ReadFile on Windows can stall native libraries inspecting stdin.
        while peek(handle, None, 0, None, ctypes.byref(available), None) and not available.value:
            sleep(0.1)
    else:
        select.select([descriptor], [], [])


def serve() -> None:
    # Desktop inference uses registered local weights. Research acquisition uses a separate CLI.
    os.environ["YOLO_OFFLINE"] = "true"
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    startup = sys.stdin.buffer.readline(STARTUP_LIMIT + 1)
    if len(startup) > STARTUP_LIMIT or not startup.endswith(b"\n"):
        raise ValueError("Invalid startup framing")
    settings = EngineSettings.model_validate_json(startup)
    server = DesktopServer(
        uvicorn.Config(
            create_app(settings),
            host=LOOPBACK,
            log_config=None,
            access_log=False,
            proxy_headers=False,
            server_header=False,
            ws="none",
            lifespan="on",
            timeout_graceful_shutdown=2,
        )
    )

    def watch_parent() -> None:
        # The supervisor owns the only write handle and closes it during exit.
        try:
            wait_for_parent()
        finally:
            server.should_exit = True

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind((LOOPBACK, 0))
        listener.listen()
        Thread(target=watch_parent, daemon=True, name="hodos-parent-watch").start()
        server.run(sockets=[listener])


def main() -> int:
    if sys.argv[1:2] == ["research"]:
        from hodos.research_cli import run

        return run(sys.argv[2:])
    parser = argparse.ArgumentParser(description="Hodos local research engine")
    parser.add_argument("mode", choices=("serve", "capabilities"))
    args = parser.parse_args()
    configure_logging()
    try:
        if args.mode == "serve":
            serve()
        else:
            capabilities = collect_capabilities()
            print(capabilities.model_dump_json())
            return 0 if capabilities.gpu.status == "verified" else 2
    except Exception as exc:
        LOGGER.error("engine_failed", extra={"error_type": type(exc).__name__})
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
