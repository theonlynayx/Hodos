"""Process-wide GPU lease shared by analysis and research commands."""

import sys
from contextlib import contextmanager
from pathlib import Path


class GpuBusy(RuntimeError):
    """The requested physical GPU is already in use by Hodos."""


@contextmanager
def runtime_lease(root: Path, slot: str):
    directory = root / "artifacts" / "runtime"
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / f"{slot}.lock").open("a+b") as stream:
        stream.seek(0)
        if sys.platform == "win32":
            import msvcrt

            try:
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                raise GpuBusy("The requested GPU is occupied by a Hodos job") from exc
            try:
                yield
            finally:
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            try:
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise GpuBusy("The requested GPU is occupied by a Hodos job") from exc
            try:
                yield
            finally:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def gpu_lease(root: Path, device: int):
    return runtime_lease(root, f"gpu-{device}")
