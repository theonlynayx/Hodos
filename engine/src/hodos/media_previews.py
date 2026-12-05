"""Disposable thumbnails for verified local project media."""

from __future__ import annotations

import io
import math
from pathlib import Path
from tempfile import NamedTemporaryFile

from hodos.projects import Media, Project, ProjectError
from hodos.research import storage_guard

IMAGE_EXTENSIONS = {"jpeg", "jpg", "png", "webp"}
MAX_PIXELS = 40_000_000


def thumbnail(project: Project, media: Media, cache: Path) -> bytes:
    path = project.media_path(media)
    state = project.media_state(media)
    if path is None or state != "verified":
        raise ProjectError(f"media_{state}")
    # Cache entries are keyed by verified content.
    cache.mkdir(exist_ok=True, parents=True)
    candidate = cache / f"{media.sha256}.jpg"
    try:
        return candidate.read_bytes()
    except FileNotFoundError:
        pass
    data = render_thumbnail(path, media.extension)
    state = project.media_state(media)
    if state != "verified":
        raise ProjectError(f"media_{state}")
    storage_guard(cache, len(data))
    with NamedTemporaryFile(dir=cache, delete=False) as output:
        temp = Path(output.name)
        try:
            output.write(data)
        except BaseException:
            output.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        temp.replace(candidate)
    finally:
        temp.unlink(missing_ok=True)
    return data


def render_thumbnail(path: Path, extension: str) -> bytes:
    from PIL import Image, ImageOps, UnidentifiedImageError

    try:
        if extension in IMAGE_EXTENSIONS:
            with Image.open(path) as original:
                if original.width * original.height > MAX_PIXELS:
                    raise ProjectError("media_format")
                image = ImageOps.exif_transpose(original).convert("RGB")
        else:
            import cv2

            capture = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG)
            try:
                width = capture.get(cv2.CAP_PROP_FRAME_WIDTH)
                height = capture.get(cv2.CAP_PROP_FRAME_HEIGHT)
                if not math.isfinite(width * height) or not 0 < width * height <= MAX_PIXELS:
                    raise ProjectError("media_format")
                ok, frame = capture.read()
                if not ok or frame is None or frame.shape[0] * frame.shape[1] > MAX_PIXELS:
                    raise ProjectError("media_format")
                image = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            finally:
                capture.release()
        image.thumbnail((320, 200))
        output = io.BytesIO()
        image.save(output, format="JPEG", quality=80)
        return output.getvalue()
    except (
        UnidentifiedImageError,
        Image.DecompressionBombError,
        ImportError,
        OSError,
        ValueError,
    ) as error:
        raise ProjectError("media_format") from error


def inspect_media(project: Project, media: Media) -> dict[str, object]:
    from PIL import Image

    path = project.media_path(media)
    state = project.media_state(media)
    if path is None or state != "verified":
        raise ProjectError(f"media_{state}")
    try:
        if media.extension in IMAGE_EXTENSIONS:
            with Image.open(path) as image:
                width, height = image.size
                orientation = image.getexif().get(274)
                if orientation in {5, 6, 7, 8}:
                    width, height = height, width
                created = image.getexif().get_ifd(34665).get(36867)
                return {
                    "width": width,
                    "height": height,
                    "capture_time": created if isinstance(created, str) else None,
                }
        import cv2

        capture = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG)
        try:

            def positive(prop: int) -> float | None:
                value = float(capture.get(prop))
                return value if math.isfinite(value) and value > 0 else None

            fps = positive(cv2.CAP_PROP_FPS)
            frames = positive(cv2.CAP_PROP_FRAME_COUNT)
            width = positive(cv2.CAP_PROP_FRAME_WIDTH)
            height = positive(cv2.CAP_PROP_FRAME_HEIGHT)
            return {
                "width": int(width) if width else None,
                "height": int(height) if height else None,
                "fps": fps,
                "duration_seconds": frames / fps if fps and frames else None,
            }
        finally:
            capture.release()
    except (ImportError, OSError, ValueError, Image.DecompressionBombError) as error:
        raise ProjectError("media_format") from error
