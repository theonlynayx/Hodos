"""Project-local annotation storage, verified frames, and immutable reference export."""

import csv
import io
from uuid import uuid4

from hodos.annotation_agreement import agreement, current
from hodos.annotation_types import (
    SCHEMA,
    MarkInput,
    MediaIdentity,
    Panel,
    PanelInput,
    PassageMark,
    Resolution,
    ResolutionInput,
    Revision,
    Submission,
)
from hodos.detection import image_inputs, video_capture
from hodos.projects import Project, ProjectError
from hodos.research import now

KIND = "annotation-panel-v1"
PANEL_LIMIT = 120


def media_file(project: Project, key: str):
    items = project.media(key)
    if not items:
        raise KeyError(key)
    item = items[0]
    path = project.media_path(item)
    if path is None or project.media_state(item) != "verified":
        raise ProjectError("media_changed")
    return item, path


def decoded_metadata(project: Project, key: str) -> MediaIdentity:
    item, path = media_file(project, key)
    if item.extension in {"png", "jpg", "jpeg", "webp"}:
        _, image = image_inputs(path, item.sha256)
        return MediaIdentity(
            id=item.id,
            sha256=item.sha256,
            name=item.name,
            width=image.width,
            height=image.height,
            frames=1,
            clock="still",
        )
    with video_capture(path) as (capture, cv, fps, frames):
        if frames is None or not 1 <= frames <= 18000:
            raise ValueError("Invalid annotation video length")
        height, width = at_frame(capture, cv, 0, fps).shape[:2]
        for index in (frames // 2, frames - 1):
            image = at_frame(capture, cv, index, fps)
            if image.shape[:2] != (height, width):
                raise ValueError("Annotation media dimensions changed")
        return MediaIdentity(
            id=item.id,
            sha256=item.sha256,
            name=item.name,
            width=width,
            height=height,
            frames=frames,
            fps=fps,
            clock="nominal_fps",
        )


def at_frame(capture, cv, index, fps):
    if not capture.set(cv.CAP_PROP_POS_FRAMES, index):
        raise ValueError("Cannot seek annotation frame")
    ok, frame = capture.read()
    pts = capture.get(cv.CAP_PROP_POS_MSEC) / 1000
    if (
        not ok
        or round(capture.get(cv.CAP_PROP_POS_FRAMES)) != index + 1
        or abs(pts - index / fps) > 0.5 / fps + 0.001
    ):
        raise ValueError("Annotation media requires a registered constant-rate timeline")
    return frame


def frame_image(project: Project, panel: Panel, index: int) -> bytes:
    panel.frame_identity(index)
    item, path = media_file(project, panel.media_id)
    if item.sha256 != panel.media.sha256:
        raise ValueError("Panel source changed")
    if panel.media.fps is None:
        image, _ = image_inputs(path, item.sha256)
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=92)
        return buffer.getvalue()
    with video_capture(path) as (capture, cv, fps, frames):
        if (fps, frames) != (panel.media.fps, panel.media.frames):
            raise ValueError("Panel source timeline changed")
        pixels = at_frame(capture, cv, index, fps)
        if pixels.shape[:2] != (panel.media.height, panel.media.width):
            raise ValueError("Panel source dimensions changed")
        ok, data = cv.imencode(".jpg", pixels, [cv.IMWRITE_JPEG_QUALITY, 92])
        if not ok:
            raise ValueError("Cannot encode annotation frame")
        return data.tobytes()


def fetch(db, key: str) -> Panel:
    row = db.execute("SELECT payload FROM records WHERE kind=? AND id=?", (KIND, key)).fetchone()
    if not row:
        raise KeyError(key)
    return Panel.model_validate_json(row[0])


def metadata(panel: Panel) -> dict:
    return panel.model_dump(mode="json", exclude={"revisions", "resolutions", "submissions"}) | {
        "submitted_count": len(panel.submissions)
    }


def create(project: Project, data: PanelInput) -> Panel:
    media = decoded_metadata(project, data.media_id)
    if data.end >= media.frames or (data.task == "passage" and media.fps is None):
        raise ValueError("Window exceeds source")
    included = []
    if data.task == "surface":
        count = min(data.sample_count, data.end - data.start + 1)
        included = [
            data.start + round((data.end - data.start) * i / max(1, count - 1))
            for i in range(count)
        ]
    panel = Panel(
        **data.model_dump(), id=uuid4().hex, created_at=now(), media=media, frames=included
    )
    with project.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        existing = db.execute("SELECT payload FROM records WHERE kind=?", (KIND,)).fetchall()
        if len(existing) >= PANEL_LIMIT:
            raise ValueError("Project annotation panel limit")
        for (entry,) in existing:
            other = Panel.model_validate_json(entry)
            if panel.origin != "independent_human" or other.origin != "independent_human":
                continue
            shared = (
                other.media.sha256 == media.sha256
                or other.provenance.camera_group.casefold()
                == panel.provenance.camera_group.casefold()
                or other.provenance.sequence_group.casefold()
                == panel.provenance.sequence_group.casefold()
            )
            if shared and other.split != data.split:
                raise ValueError("Camera, sequence or source belongs to another research split")
        db.execute(
            "INSERT INTO records VALUES (?,?,?,?)",
            (KIND, panel.id, media.id, panel.model_dump_json()),
        )
    return panel


def get(project: Project, key: str) -> Panel:
    with project.connect(True) as db:
        return fetch(db, key)


def list_panels(project: Project):
    with project.connect(True) as db:
        rows = db.execute("SELECT payload FROM records WHERE kind=? ORDER BY rowid DESC", (KIND,))
        return [metadata(Panel.model_validate_json(row[0])) for row in rows]


def can_review(panel: Panel, actor: str):
    if actor != panel.reviewer or len(panel.submissions) != 2:
        raise ProjectError("annotation_not_ready")


def edit(project: Project, key: str, action):
    with project.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        panel = fetch(db, key)
        if panel.sealed_at:
            raise ProjectError("annotation_sealed")
        action(panel)
        # Revalidate limits and values before committing any appended records.
        valid = Panel.model_validate_json(panel.model_dump_json())
        db.execute(
            "UPDATE records SET payload=? WHERE kind=? AND id=?",
            (valid.model_dump_json(), KIND, key),
        )
    return panel


def can_annotate(panel: Panel, actor: str):
    if actor not in panel.annotators or any(row.annotator == actor for row in panel.submissions):
        raise ProjectError("annotation_not_editable")


def save_mark(project: Project, key: str, observation: MarkInput):
    def append(panel: Panel):
        can_annotate(panel, observation.annotator)
        media_file(project, panel.media_id)
        if observation.mark.task != panel.task:
            raise ValueError("Annotation task differs from the panel")
        if isinstance(observation.mark, PassageMark) and (
            not panel.line or observation.mark.line_id != panel.line.id
        ):
            raise ValueError("Passage line differs from the frozen line")
        frame = panel.frame_identity(observation.frame)
        history = [row for row in panel.revisions if row.id == observation.annotation_id]
        previous = history[-1] if history else None
        if observation.annotation_id and (
            previous is None
            or previous.revision != observation.previous_revision
            or previous.observation.annotator != observation.annotator
        ):
            raise ProjectError("annotation_revision_conflict")
        timestamp = now()
        panel.revisions.append(
            Revision(
                id=previous.id if previous else uuid4().hex,
                revision=previous.revision + 1 if previous else 1,
                source_sha256=panel.media.sha256,
                origin=panel.origin,
                frame=frame,
                created_at=previous.created_at if previous else timestamp,
                modified_at=timestamp,
                observation=observation,
            )
        )

    return edit(project, key, append).revisions[-1]


def submit(project: Project, key: str, actor: str):
    def complete(panel: Panel):
        can_annotate(panel, actor)
        media_file(project, panel.media_id)
        panel.submissions.append(Submission(annotator=actor, submitted_at=now()))

    edit(project, key, complete)


def view(panel: Panel, actor: str) -> dict:
    if actor in panel.annotators:
        return {
            "records": current(panel, actor),
            "submitted": any(row.annotator == actor for row in panel.submissions),
        }
    can_review(panel, actor)
    measures, items = agreement(panel)
    return {
        "agreements": measures,
        "items": items,
        "resolutions": {entry.item: entry for entry in panel.resolutions},
    }


def resolve(project: Project, key: str, decision: ResolutionInput):
    def append(panel: Panel):
        can_review(panel, decision.reviewer)
        _, cases = agreement(panel)
        case = next((row for row in cases if row["id"] == decision.item), None)
        if case is None or (decision.choose != "exclude" and case[decision.choose] is None):
            raise ValueError("Unknown adjudication item or unavailable revision")
        panel.resolutions.append(Resolution(**decision.model_dump(), resolved_at=now()))

    edit(project, key, append)


def seal(project: Project, key: str, actor: str):
    def finalize(panel: Panel):
        can_review(panel, actor)
        _, cases = agreement(panel)
        if {row["id"] for row in cases} - {item.item for item in panel.resolutions}:
            raise ProjectError("annotation_not_ready")
        panel.sealed_at = now()

    edit(project, key, finalize)


def export(panel: Panel, actor: str):
    result = {"schema_version": SCHEMA, "panel": metadata(panel)}
    if actor in panel.annotators:
        if not any(row.annotator == actor for row in panel.submissions):
            raise ProjectError("annotation_not_ready")
        return result | {
            "kind": "independent_submission",
            "annotator": actor,
            "revisions": [row for row in panel.revisions if row.observation.annotator == actor],
            "submission": next(row for row in panel.submissions if row.annotator == actor),
        }
    can_review(panel, actor)
    if not panel.sealed_at:
        raise ProjectError("annotation_not_ready")
    measures, items = agreement(panel)
    chosen = {entry.item: entry.choose for entry in panel.resolutions}
    return result | {
        "kind": "adjudicated_reference",
        "revisions": panel.revisions,
        "submissions": panel.submissions,
        "adjudication_history": panel.resolutions,
        "agreement": measures,
        "frame_manifest": [
            panel.frame_identity(index)
            for index in (
                panel.frames
                if panel.task == "surface"
                else sorted({panel.start, panel.end, *(r.frame.index for r in panel.revisions)})
            )
        ],
        "reference": [
            {"item": row["id"], "revision": row[chosen[row["id"]]]}
            for row in items
            if chosen[row["id"]] != "exclude"
        ],
    }


def summary_csv(result: dict) -> str:
    dest = io.StringIO(newline="")
    writer = csv.writer(dest, lineterminator="\n")
    writer.writerow(["schema", "source_sha256", "split", "task", "origin", "metric", "value"])
    panel = result["panel"]
    prefix = [
        result["schema_version"],
        panel["media"]["sha256"],
        panel["split"],
        panel["task"],
        panel["origin"],
    ]
    counts = {"revisions": len(result["revisions"])}
    if result["kind"] == "adjudicated_reference":
        counts["reference_records"] = len(result["reference"])
        counts.update({k: v for k, v in result["agreement"].items() if not isinstance(v, dict)})
    for metric, value in counts.items():
        writer.writerow([*prefix, metric, value])
    return dest.getvalue()
