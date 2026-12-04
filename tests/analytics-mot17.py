"""Evaluate one frozen MOT17 pedestrian street clip using publisher annotations."""

import argparse
import csv
import io
import json
from collections import defaultdict
from datetime import UTC, datetime
from hashlib import file_digest
from pathlib import Path
from zipfile import ZipFile

import cv2
import numpy as np
from PIL import Image

from hodos.analytics import as_csv, calculate
from hodos.analytics_eval import AnnotationPanel, HumanPassage, score
from hodos.datasets import retrieve
from hodos.detection import analyze
from hodos.detection_types import DetectionConfig
from hodos.gpu_lock import gpu_lease
from hodos.public_data import RemoteZip, difference_hash
from hodos.research import (
    sha256,
    storage_guard,
    tree_bytes,
    verify_hash,
    workspace,
    write_json,
)
from hodos.tracking_types import Line, Point, crosses

BASE = "https://motchallenge.net"
VIDEO = f"{BASE}/sequenceVideos/MOT17-04-DPM-raw.mp4"
LABELS = f"{BASE}/data/MOT17Labels.zip"
ARCHIVE = f"{BASE}/data/MOT17.zip"
LICENSE = "https://creativecommons.org/licenses/by-nc-sa/3.0/"
VIDEO_HASH = "ab0d2fc03bce5e112abe9a173de7a2d70b39875c0af3eca49d6160c6e317e495"
LABEL_HASH = "0aa79322e91583369f42f17c4d79a0b145380d8732487bba59272048dc82b2b9"
SEQUENCE = "train/MOT17-04-DPM"
LINE = Line(id="central", start=(0.5, 0.40), end=(0.5, 0.99))
FPS = 30
FRAMES = 1050
TOLERANCE = 1.0
DEVELOPMENT_SEQUENCE = "train/MOT17-09-DPM"
DEVELOPMENT_VIDEO = f"{BASE}/sequenceVideos/MOT17-09-DPM-raw.mp4"
DEVELOPMENT_HASH = "44472faa5643b173fa9b0d4837d3018cd1f5c4a3f13ab4bc9f865cf552022f9d"


def compare_frames(video: Path, output: Path, *, sequence=SEQUENCE, frames=FRAMES):
    """Match endpoint and midpoint video frames to source archive JPEGs."""
    capture = cv2.VideoCapture(str(video))
    checks = []
    try:
        assert capture.get(cv2.CAP_PROP_FRAME_COUNT) == frames
        assert capture.get(cv2.CAP_PROP_FPS) == FPS
        archive = RemoteZip(ARCHIVE, 5_860_214_001)
        with ZipFile(archive) as files:
            for index in (0, (frames - 1) // 2, frames - 1):
                capture.set(cv2.CAP_PROP_POS_FRAMES, index)
                ok, frame = capture.read()
                assert ok
                observed = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                entry = f"MOT17/{sequence}/img1/{index + 1:06d}.jpg"
                with Image.open(io.BytesIO(files.read(entry))) as original:
                    distance = (
                        difference_hash(original) ^ difference_hash(observed)
                    ).bit_count()
                    reference = np.asarray(
                        original.convert("L").resize((120, 68)), dtype=float
                    )
                    taken = np.asarray(
                        observed.convert("L").resize((120, 68)), dtype=float
                    )
                    error = float(np.abs(reference - taken).mean())
                if error >= 6 or distance > 6:
                    raise ValueError(
                        f"Frame registration failed at {index}: {distance}, {error}"
                    )
                checks.append(
                    {
                        "frame_index": index,
                        "archive_entry": entry,
                        "dhash_distance": distance,
                        "mean_luma_error": error,
                    }
                )
        write_json(
            output,
            {
                "archive": ARCHIVE,
                "etag": archive.etag,
                "bytes_transferred": archive.transferred,
                "checks": checks,
                "video_sha256": sha256(video),
            },
        )
    finally:
        capture.release()


def published_passages(archive: Path, sequence=SEQUENCE):
    with ZipFile(archive) as files:
        gt = files.read(f"{sequence}/gt/gt.txt").decode("ascii")
    tracks: dict[int, list[tuple[int, Point]]] = defaultdict(list)
    for frame, ident, x, y, w, h, valid, category, visibility in csv.reader(
        io.StringIO(gt)
    ):
        if valid == category == "1" and float(visibility) >= 0.5:
            point = ((float(x) + float(w) / 2) / 1920, (float(y) + float(h)) / 1080)
            if all(0 <= value <= 1 for value in point):
                tracks[int(ident)].append((int(frame), point))
    events = []
    for points in tracks.values():
        prior_frame = -1
        prior = None
        last_count = -float("inf")
        for frame, point in sorted(points):
            if frame != prior_frame + 1:
                prior = None
            prior_frame = frame
            if abs(point[0] - 0.5) < 0.015:
                continue
            timestamp = (frame - 1) / FPS
            # The oriented downward line has a positive signed side on image-left.
            if (
                prior
                and (prior[0] < 0.5) != (point[0] < 0.5)
                and crosses(prior, point, LINE.start, LINE.end)
                and timestamp - last_count >= 1
            ):
                events.append(
                    HumanPassage(
                        line=LINE.id,
                        canonical_id=9,
                        direction="negative_to_positive"
                        if point[0] < 0.5
                        else "positive_to_negative",
                        seconds=timestamp,
                    )
                )
                last_count = timestamp
            prior = point
    return (
        sorted(events, key=lambda row: row.seconds),
        len(tracks),
        sum(map(len, tracks.values())),
    )


def sampled_hashes(video: Path, frames: int):
    source = cv2.VideoCapture(str(video))
    try:
        for index in range(0, frames, FPS):
            source.set(cv2.CAP_PROP_POS_FRAMES, index)
            ok, frame = source.read()
            if not ok:
                raise OSError(f"Cannot decode media frame {index}")
            yield (
                index,
                difference_hash(
                    Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                ),
            )
    finally:
        source.release()


def check_overlap(
    root: Path, video: Path, output: Path, *, frames=FRAMES, reserved=None
):
    reference = json.loads(
        (root / "data/kitti-independent/coco-fingerprints.json").read_bytes()
    )
    hashes = list(map(int, reference["dhash"]))
    reserved_hashes = (
        [value for _, value in sampled_hashes(reserved, FRAMES)] if reserved else []
    )
    samples = []
    for index, digest in sampled_hashes(video, frames):
        row = {
            "frame": index,
            "minimum_hamming": min((digest ^ value).bit_count() for value in hashes),
        }
        if reserved_hashes:
            row["minimum_hamming_reserved"] = min(
                (digest ^ value).bit_count() for value in reserved_hashes
            )
        samples.append(row)
    if min(row["minimum_hamming"] for row in samples) <= 4:
        raise ValueError("Potential overlap with COCO development images")
    if reserved_hashes and min(row["minimum_hamming_reserved"] for row in samples) <= 4:
        raise ValueError("Potential overlap with the reserved MOT17 camera")
    write_json(
        output,
        {
            "clip": sha256(video),
            **({"reserved_clip": sha256(reserved)} if reserved else {}),
            "checked_reference_manifest": reference["manifest"],
            "reference_images": len(hashes),
            "screening_threshold": 4,
            "frames": samples,
        },
    )


def prepare_development(root: Path):
    reference = root / "data/analytics-independent/mot17-04"
    labels = reference / "MOT17Labels.zip"
    verify_hash(labels, LABEL_HASH)
    verify_hash(reference / "source.mp4", VIDEO_HASH)
    source = root / "data/analytics-development/mot17-09"
    output = root / "artifacts/refinement/v0.10/mot17-09"
    if (output / "provenance.json").exists():
        raise FileExistsError("The development panel already has a provenance record.")
    storage_guard(root, 32 * 1024**2, dataset_used=tree_bytes(root / "data"))
    source.mkdir(parents=True, exist_ok=True)
    video = source / "source.mp4"
    if not video.is_file():
        retrieve(DEVELOPMENT_VIDEO, video, 15_326_116, 15_326_116)
    verify_hash(video, DEVELOPMENT_HASH)
    compare_frames(
        video, output / "alignment.json", sequence=DEVELOPMENT_SEQUENCE, frames=525
    )
    check_overlap(
        root,
        video,
        output / "overlap-audit.json",
        frames=525,
        reserved=reference / "source.mp4",
    )
    entry = f"{DEVELOPMENT_SEQUENCE}/gt/gt.txt"
    with ZipFile(labels) as bundle, bundle.open(entry) as stream:
        label_digest = file_digest(stream, "sha256").hexdigest()
    events, tracks, boxes = published_passages(labels, DEVELOPMENT_SEQUENCE)
    write_json(
        output / "development-passages.json",
        [item.model_dump(mode="json") for item in events],
    )
    write_json(
        output / "provenance.json",
        {
            "role": "development_only",
            "source_url": DEVELOPMENT_VIDEO,
            "source_page": f"{BASE}/data/MOT17/",
            "publisher": "MOTChallenge / Technical University of Munich",
            "acquired_at": datetime.now(UTC).isoformat(),
            "license": LICENSE,
            "redistribution": "Noncommercial with attribution and share-alike; local research evidence.",
            "video_bytes": video.stat().st_size,
            "video_sha256": sha256(video),
            "frame_count": 525,
            "fps": FPS,
            "label_entry": entry,
            "label_entry_sha256": label_digest,
            "label_archive_sha256": LABEL_HASH,
            "eligible_tracks": tracks,
            "eligible_annotated_boxes": boxes,
            "derived_passages": len(events),
            "geometry": LINE.model_dump(mode="json"),
        },
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify-alignment", action="store_true")
    mode.add_argument("--prepare-development", action="store_true")
    args = parser.parse_args()
    root = workspace()
    if args.prepare_development:
        prepare_development(root)
        return
    data = root / "data/analytics-independent/mot17-04"
    out = root / "artifacts/analysis/verification/v06-mot17-04"
    out.mkdir(parents=True, exist_ok=True)
    video, labels = data / "source.mp4", data / "MOT17Labels.zip"
    verify_hash(video, VIDEO_HASH)
    verify_hash(labels, LABEL_HASH)
    if args.verify_alignment:
        compare_frames(video, out / "alignment.json")
        check_overlap(root, video, out / "overlap-audit.json")
        return
    if not (out / "alignment.json").is_file():
        raise ValueError("Verify archive-to-video frame registration first")
    if (out / "evaluation.json").exists():
        raise FileExistsError(out / "evaluation.json")
    events, annotated_tracks, annotated_rows = published_passages(labels)
    panel = AnnotationPanel(
        source_sha256=VIDEO_HASH,
        source_url=VIDEO,
        license=LICENSE,
        annotation_source=f"MOTChallenge published human boxes. {LABELS} {SEQUENCE}/gt/gt.txt",
        reviewer="MOTChallenge benchmark annotation team; deterministic passage derivation in Hodos",
        reviewed_on=datetime.now(UTC).date().isoformat(),
        duration_seconds=35,
        lines=[LINE],
        events=events,
    )
    write_json(out / "derived-human-passages.json", panel)
    write_json(
        out / "provenance.json",
        {
            "publisher": "MOTChallenge / Technical University of Munich",
            "source_page": f"{BASE}/data/MOT17/",
            "license": LICENSE,
            "intended_use": "Reserved local noncommercial pedestrian passage-count evaluation",
            "redistribution": "Attribution, noncommercial use and share-alike conditions apply",
            "video": {"url": VIDEO, "sha256": VIDEO_HASH},
            "labels": {
                "url": LABELS,
                "sha256": LABEL_HASH,
                "entry": f"{SEQUENCE}/gt/gt.txt",
            },
            "verified_utc": datetime.now(UTC).isoformat(),
            "annotation_track_ids": annotated_tracks,
            "eligible_source_boxes": annotated_rows,
        },
    )
    settings = DetectionConfig.model_validate(
        {
            "model_id": "coco2017-yolo11n-seg-main",
            "task": "scene",
            "kind": "video",
            "camera_mode": "stationary",
            "extension": "mp4",
            "device": "cuda",
            "sample_hz": 5,
            "confidence": 0.15,
            "image_size": 640,
            "allow_experimental": True,
            "classes": [9],
            "tracking": {"lines": [LINE]},
            "scene": {"semantic_model_id": "kitti-segformer-b0-main"},
        }
    )
    with gpu_lease(root, 0):
        result = analyze(
            root, "v06-mot17-04", video, settings, lambda *_: True, digest=VIDEO_HASH
        )
    if result.status != "completed":
        raise ValueError(result.errors)
    report = calculate(result)
    write_json(out / "scene.json", result)
    write_json(out / "analytics.json", report)
    (out / "analytics.csv").write_text(as_csv(report), encoding="utf-8", newline="")
    evaluation = score(report, panel, TOLERANCE)
    evaluation["annotation_track_ids"] = annotated_tracks
    evaluation["source_annotation_rows"] = annotated_rows
    evaluation["analytics_sha256"] = sha256(out / "analytics.json")
    evaluation["annotations_sha256"] = sha256(out / "derived-human-passages.json")
    write_json(out / "evaluation.json", evaluation)
    print(
        {
            key: evaluation[key]
            for key in ("eligible_seconds", "human_count", "predicted_count", "rows")
        }
    )


if __name__ == "__main__":
    main()
