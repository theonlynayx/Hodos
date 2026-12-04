"""Freeze perception, replay ByteTrack on development, then assess the reserved panels."""

import argparse
import csv
import io
import json
from collections import Counter, defaultdict
from configparser import ConfigParser
from hashlib import sha256 as hash_bytes
from pathlib import Path
from time import perf_counter
from zipfile import ZipFile

from hodos.analytics_eval import AnnotationPanel, score_passages
from hodos.detection import analyze, image_inputs, inference_runtime, original_box, resolve_model
from hodos.detection_types import AnalysisResult, Detection, DetectionConfig
from hodos.gpu_lock import gpu_lease
from hodos.research import (
    DatasetRecord,
    ModelRecord,
    Registry,
    now,
    sha256,
    storage_guard,
    verify_hash,
    workspace,
    write_json,
)
from hodos.tracking import TrackSession
from hodos.tracking_eval import LABEL_HASH as KITTI_LABEL_HASH
from hodos.tracking_eval import PANEL, tracking_manifest
from hodos.tracking_refinement_metrics import id_scores, identity_metrics
from hodos.tracking_types import Line, TrackingConfig
from hodos.training import offline_runtime

OUT = Path("artifacts/refinement/v0.10.4")
CONFIG = Path("configs/refinement/bytetrack-v0104.json")
STATIONARY_DEV = Path("artifacts/refinement/v0.10/mot17-09")
STATIONARY_TEST = Path("artifacts/analysis/verification/v06-mot17-04")
LABEL_ARCHIVE = Path("data/analytics-independent/mot17-04/MOT17Labels.zip")
MOT_LABEL_SHA = "0aa79322e91583369f42f17c4d79a0b145380d8732487bba59272048dc82b2b9"


def read(path: Path):
    return json.loads(path.read_bytes())


def freeze(path: Path, plan: dict):
    if path.exists():
        if read(path)["plan"] != plan:
            raise ValueError(f"Frozen protocol differs: {path.name}")
    else:
        write_json(path, {"frozen_at": now(), "plan": plan})
    return sha256(path)


def model_hashes(root: Path, config):
    registry = Registry(root)
    results = {}
    for key in ("instance", "detector", "semantic"):
        name = config["perception"][key]
        record = registry.read("models", name, ModelRecord)
        results[name] = verify_hash(root / record.weight_path, record.weight_sha256)
    return results


def video_specs(root: Path, reserved: bool):
    if reserved:
        p = read(root / STATIONARY_TEST / "provenance.json")
        return {
            "mot17-04": (
                Path("data/analytics-independent/mot17-04/source.mp4"),
                p["video"]["sha256"],
                p["labels"]["entry"],
                1050,
                30,
            ),
        }
    p = read(root / STATIONARY_DEV / "provenance.json")
    m = read(root / OUT / "mobile-provenance.json")
    return {
        "mot17-09": (
            Path("data/analytics-development/mot17-09/source.mp4"),
            p["video_sha256"],
            p["label_entry"],
            p["frame_count"],
            p["fps"],
        ),
        "mot17-05": (
            Path("data/analytics-development/mot17-05/source.mp4"),
            m["video_sha256"],
            m["label_member"],
            m["frames"],
            m["fps"],
        ),
    }


def video_capture_rows(root: Path, name: str, video, model: str, protocol, lock: str):
    path, fingerprint, _, frame_count, fps = video
    verify_hash(root / path, fingerprint)
    settings = protocol["perception"]
    conf = settings["capture_floor"]
    cache = root / OUT / f"cache-{name}-{model}.json"
    identity = {
        "lock_sha256": lock,
        "source_sha256": fingerprint,
        "model": model,
        "floor": conf,
        "hz": 10,
        "checkpoint_sha256": protocol["checkpoints"][model],
    }
    if cache.exists():
        existing = read(cache)
        if existing["identity"] != identity:
            raise ValueError("Prediction cache does not match the frozen lock")
        return existing
    configuration = DetectionConfig(
        model_id=model,
        kind="video",
        extension="mp4",
        device="cuda",
        task=("instance" if model == settings["instance"] else "detect"),
        sample_hz=10,
        confidence=conf,
        classes=[9],
        iou=settings["nms_iou"],
        image_size=settings["image_size"],
        allow_experimental=True,
    )
    started = perf_counter()
    with gpu_lease(root, 0):
        result = analyze(
            root,
            f"tracking-capture-{name}",
            root / path,
            configuration,
            lambda *_: True,
            digest=fingerprint,
        )
    if (
        result.status != "completed"
        or result.decoded_frames != frame_count
        or not result.source
        or result.source.fps != fps
        or result.model.checkpoint_sha256 != identity["checkpoint_sha256"]
        or result.runtime["device"] != "cuda"
    ):
        raise ValueError(f"Unexpected decoded video or checkpoint: {name} {result.errors}")
    rows = []
    for frame in result.frames:
        if (
            frame.timestamp_seconds is None
            or abs(frame.timestamp_seconds - frame.frame_index / fps) > 0.01
        ):
            raise ValueError("Video timestamps do not align with publisher frame indexing")
        rows.append(
            {
                "frame": frame.frame_index,
                "seconds": frame.timestamp_seconds,
                "clock": frame.timestamp_source,
                "width": frame.width,
                "height": frame.height,
                "boxes": [
                    item.model_dump(exclude={"mask", "mask_raster", "track_id"})
                    for item in frame.detections
                ],
            }
        )
    payload = {
        "identity": identity,
        "source": result.source.model_dump(),
        "runtime": result.runtime,
        "config": configuration.model_dump(),
        "capture_seconds": perf_counter() - started,
        "frames": rows,
    }
    write_json(cache, payload)
    return payload


def mot_labels(root: Path, member: str, width: int, height: int, minimum: float):
    archive = root / LABEL_ARCHIVE
    verify_hash(archive, MOT_LABEL_SHA)
    with ZipFile(archive) as zip_file:
        content = zip_file.read(member)
        info = ConfigParser()
        info.read_string(zip_file.read(member.removesuffix("gt/gt.txt") + "seqinfo.ini").decode())
    original_width = info.getint("Sequence", "imWidth")
    original_height = info.getint("Sequence", "imHeight")
    if original_width * height != original_height * width:
        raise ValueError("MOT media and annotation aspect ratios differ")
    sx, sy = width / original_width, height / original_height
    frames = defaultdict(lambda: ([], []))
    for frame, ident, x, y, w, h, valid, cls, visibility in csv.reader(
        io.StringIO(content.decode("ascii"))
    ):
        xx, yy, ww, hh = map(float, (x, y, w, h))
        box = original_box([xx * sx, yy * sy, (xx + ww) * sx, (yy + hh) * sy], width, height)
        if box is None:
            continue
        targets, ignored = frames[int(frame) - 1]
        if valid == cls == "1" and float(visibility) >= minimum:
            targets.append((9, int(ident), box.model_dump(), float(visibility)))
        else:
            ignored.append(box.model_dump())
    return frames, hash_bytes(content).hexdigest()


def tracking_config(base, changes, line: Line | None):
    limits = {key: val for key, val in changes.items() if key not in {"sample_hz", "floor"}}
    return TrackingConfig.model_validate(
        base["tracking"] | limits | {"lines": [line] if line else []}
    )


def sample_rows(rows, hz: float):
    next_sample = 0.0
    for row in rows:
        if row["seconds"] + 1e-6 >= next_sample:
            yield row
            next_sample = (int(row["seconds"] * hz + 1e-6) + 1) / hz


def passage_summary(tracks, annotation, spans, tolerance):
    result = score_passages(tracks.events, annotation, spans, tolerance)
    tp = result["human_count"] - result["missed"]
    fp, fn = result["unmatched_predictions"], result["missed"]
    pairs = []
    for single in result["rows"]:
        key = (single["line"], single["direction"], single["canonical_id"])
        actual = sorted(
            e.seconds for e in annotation.events if (e.line, e.direction, e.canonical_id) == key
        )
        predicted = sorted(
            e.seconds
            for e in tracks.events
            if (e.geometry_id, e.direction, e.canonical_id) == key
            and e.seconds <= annotation.duration_seconds
        )
        missing, extra = [], []
        i = j = 0
        while i < len(actual) and j < len(predicted):
            if abs(actual[i] - predicted[j]) <= tolerance:
                i, j = i + 1, j + 1
            elif predicted[j] < actual[i]:
                extra.append(predicted[j])
                j += 1
            else:
                missing.append(actual[i])
                i += 1
        pairs.append((key, missing + actual[i:], extra + predicted[j:]))
    # Wrong-way candidates pair only previously unmatched events from opposite directions.
    reverse = 0
    for (line, direction, category), missing, _ in pairs:
        affected = next(
            (
                extra
                for (a, b, c), _, extra in pairs
                if a == line and b != direction and c == category
            ),
            [],
        )
        for event in missing:
            match = next((time for time in affected if abs(event - time) <= tolerance), None)
            if match is not None:
                affected.remove(match)
                reverse += 1
    result.update(
        event_precision=tp / (tp + fp) if tp + fp else None,
        event_recall=tp / (tp + fn) if tp + fn else None,
        event_f1=2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None,
        total_absolute_error=abs(result["predicted_count"] - result["human_count"]),
        directional_mae=sum(r["absolute_count_error"] for r in result["rows"])
        / len(result["rows"]),
        wrong_direction_candidates=reverse,
        duplicate_candidates=sum(row["possible_duplicate_predictions"] for row in result["rows"]),
    )
    return result


def replay(
    rows,
    annotations,
    config: TrackingConfig,
    hz,
    floor,
    fps,
    camera,
    classes,
    panel=None,
    tolerance=1.0,
):
    started = perf_counter()
    session = TrackSession(config, camera, min(hz, fps))
    packets, assignments, times = [], [], []
    for row in sample_rows(rows, hz):
        detections = [
            Detection.model_validate(obj) for obj in row["boxes"] if obj["confidence"] > floor
        ]
        frame, at = row["frame"], row["seconds"]
        assigned = session.update(detections, row["width"], row["height"], frame, at)
        packets.append((frame, detections, assigned))
        assignments.append(
            {
                "frame": frame,
                "tracks": [
                    {
                        "track": value,
                        "detection": detections[index].model_dump(exclude={"mask", "mask_raster"}),
                    }
                    for index, value in assigned.items()
                ],
            }
        )
        times.append(at)
    tracks = session.finish("replay_end")
    elapsed = perf_counter() - started
    stats = identity_metrics(packets, annotations, classes)
    points = sum(len(track.trajectory) for track in tracks.tracks)
    continuous = sum(o.continuous for t in tracks.tracks for o in t.trajectory)
    spans = [
        (a, b)
        for a, b in zip(times, times[1:], strict=False)
        if 0 < b - a <= 1.6 / min(hz, fps) + 1e-8
    ]
    if camera != "stationary" and (tracks.events or tracks.counting_enabled):
        raise ValueError("Mobile replay produced stationary-camera evidence")
    stats.update(
        tracker_seconds=elapsed,
        tracking_hz=hz,
        capture_floor=floor,
        trajectory_points=points,
        continuous_points=continuous,
        continuity=continuous / points if points else None,
        eligible_tracking_seconds=sum(b - a for a, b in spans),
        lifecycle=dict(Counter(s.state for t in tracks.tracks for s in t.lifecycle)),
        passage=passage_summary(tracks, panel, spans, tolerance) if panel is not None else None,
    )
    return stats, {
        "configuration": config.model_dump(),
        "tracking": tracks.model_dump(),
        "assignments": assignments,
    }


def panel_for(root: Path, name, fingerprint, line, seconds):
    if name == "mot17-04":
        panel = AnnotationPanel.model_validate_json(
            (root / STATIONARY_TEST / "derived-human-passages.json").read_bytes()
        )
        if panel.lines != [line] or panel.source_sha256 != fingerprint:
            raise ValueError("Reserved annotated passage geometry changed")
        return panel
    provenance = read(root / STATIONARY_DEV / "provenance.json")
    return AnnotationPanel(
        source_sha256=fingerprint,
        source_url=provenance["source_url"],
        license=provenance["license"],
        annotation_source=f"Publisher MOTChallenge human boxes, {provenance['label_entry']}",
        reviewer="MOTChallenge publishers; deterministic passage derivation in Hodos",
        reviewed_on=provenance["acquired_at"][:10],
        duration_seconds=seconds,
        lines=[line],
        events=read(root / STATIONARY_DEV / "development-passages.json"),
    )


def score_video(root: Path, name, video, model, protocol, lock, arms):
    cache = video_capture_rows(root, name, video, model, protocol, lock)
    height, width = cache["source"]["height"], cache["source"]["width"]
    _, fingerprint, member, frame_count, fps = video
    mobile = name == "mot17-05"
    line = None if mobile else Line.model_validate(protocol["stationary"]["line"])
    annotation = panel_for(root, name, fingerprint, line, frame_count / fps) if line else None
    truth, digest = mot_labels(
        root, member, width, height, protocol["stationary"]["min_visibility"]
    )
    if (
        name == "mot17-09"
        and read(root / STATIONARY_DEV / "provenance.json")["label_entry_sha256"] != digest
    ):
        raise ValueError("Development labels changed")
    result = {}
    for key, changes in arms.items():
        base = protocol["baseline"]
        stats, predictions = replay(
            cache["frames"],
            truth,
            tracking_config(base, changes, line),
            changes.get("sample_hz", base["sample_hz"]),
            changes.get("floor", base["floor"]),
            fps,
            "mobile" if mobile else "stationary",
            [9],
            annotation,
            protocol["stationary"]["event_tolerance_seconds"],
        )
        proof = root / OUT / f"tracks-{name}-{key}.json"
        write_json(proof, predictions)
        result[key] = stats | {
            "predictions_sha256": sha256(proof),
            "cache_identity": cache["identity"],
            "label_member_sha256": digest,
        }
    return result


def development(root: Path):
    output = root / OUT
    if (output / "development.json").exists():
        raise FileExistsError(output / "development.json")
    output.mkdir(parents=True, exist_ok=True)
    storage_guard(root, 512 * 1024**2)
    protocol = read(root / CONFIG)
    protocol["checkpoints"] = model_hashes(root, protocol)
    videos = video_specs(root, False)
    sources = {name: verify_hash(root / v[0], v[1]) for name, v in videos.items()}
    verify_hash(root / LABEL_ARCHIVE, MOT_LABEL_SHA)
    frozen_holdouts = {
        "mot17-04-annotation": sha256(root / STATIONARY_TEST / "derived-human-passages.json"),
        "kitti-manifest": Registry(root)
        .read("datasets", PANEL, DatasetRecord)
        .checksums["manifest"],
    }
    lock = freeze(
        output / "development-lock.json",
        protocol
        | {
            "protocol_sha256": sha256(root / CONFIG),
            "videos": sources,
            "reserved_evidence": frozen_holdouts,
            "mot_label_archive": MOT_LABEL_SHA,
            "development_passages": sha256(root / STATIONARY_DEV / "development-passages.json"),
            "mobile_provenance": sha256(output / "mobile-provenance.json"),
        },
    )
    arms = {"baseline": {}} | protocol["arms"]
    stationary = score_video(
        root,
        "mot17-09",
        videos["mot17-09"],
        protocol["perception"]["instance"],
        protocol,
        lock,
        arms,
    )
    swap = score_video(
        root,
        "mot17-09",
        videos["mot17-09"],
        protocol["perception"]["detector"],
        protocol,
        lock,
        {"detector-swap": {}},
    )
    mobile = score_video(
        root,
        "mot17-05",
        videos["mot17-05"],
        protocol["perception"]["instance"],
        protocol,
        lock,
        arms,
    )
    base = stationary["baseline"]
    ordered = sorted(
        protocol["arms"],
        key=lambda k: (
            stationary[k]["passage"]["directional_mae"],
            -stationary[k]["passage"]["event_f1"],
            stationary[k]["passage"]["duplicate_candidates"],
            -stationary[k]["overall"]["idf1"],
            k,
        ),
    )
    policy = protocol["confirmation"]
    eligible = [
        k
        for k in ordered
        if stationary[k]["passage"]["directional_mae"] < base["passage"]["directional_mae"]
        and stationary[k]["passage"]["coverage"] >= policy["min_eligible_coverage"]
        and stationary[k]["passage"]["event_f1"]
        >= base["passage"]["event_f1"] - policy["max_event_f1_loss"]
    ]
    write_json(
        output / "development.json",
        {
            "lock_sha256": lock,
            "results": stationary,
            "mobile": mobile,
            "source_swap": swap,
            "nominee": eligible[0] if eligible else None,
            "exploratory_candidate": ordered[0],
            "ordered_by_counting_then_identity": ordered,
        },
    )
    print("Development", ordered, "eligible", eligible, flush=True)


def confirm(root: Path, *, alignment_correction: bool = False):
    output = root / OUT
    destination = output / "confirmation.json"
    if destination.exists():
        raise FileExistsError(destination)
    dev = read(output / "development.json")
    protocol = read(root / CONFIG)
    protocol["checkpoints"] = model_hashes(root, protocol)
    frozen_dev = read(output / "development-lock.json")["plan"]
    if frozen_dev["checkpoints"] != protocol["checkpoints"] or frozen_dev[
        "protocol_sha256"
    ] != sha256(root / CONFIG):
        raise ValueError("Development controls changed")
    candidate = dev["nominee"] or dev["exploratory_candidate"]
    arms = {"baseline": {}, candidate: protocol["arms"][candidate]}
    decision_source = output / "development.json"
    if alignment_correction:
        decision_source = output / "unscaled-labels" / "development.json"
        prior = read(decision_source)
        if any(dev[key] != prior[key] for key in ("nominee", "exploratory_candidate")):
            raise ValueError("The geometric correction cannot change the sealed candidate")
    reserved = video_specs(root, True)
    registry = Registry(root)
    dataset = registry.read("datasets", PANEL, DatasetRecord)
    holdout = {
        "mot17-04-annotation": sha256(root / STATIONARY_TEST / "derived-human-passages.json"),
        "kitti-manifest": dataset.checksums["manifest"],
    }
    if holdout != frozen_dev["reserved_evidence"]:
        raise ValueError("Reserved evidence changed after development sealing")
    lock = freeze(
        output / "confirmation-lock.json",
        {
            "development_sha256": sha256(decision_source),
            "protocol_sha256": sha256(root / CONFIG),
            "checkpoints": protocol["checkpoints"],
            "arms": arms,
            "panel": holdout,
            "expectations": protocol["confirmation"],
            "stationary_source_sha256": reserved["mot17-04"][1],
            "nominee": dev["nominee"],
        },
    )
    result = score_video(
        root,
        "mot17-04",
        reserved["mot17-04"],
        protocol["perception"]["instance"],
        protocol,
        lock,
        arms,
    )
    mobile = kitti_scores(root, dataset, protocol, lock, arms)
    write_json(
        destination,
        {
            "lock_sha256": lock,
            "stationary": result,
            "mobile": mobile,
            "candidate": candidate,
            "decision": "retain_baseline_insufficient_independent_camera_and_event_support",
            "stationary_cameras": 1,
            "vehicle_passage_ground_truth": False,
            "aligned_development_sha256": sha256(output / "development.json"),
        },
    )
    print("Confirmation", candidate, flush=True)


def kitti_scores(root, dataset, protocol, lock, arms):
    verify_hash(root / "data/kitti-v04/data_tracking_label_2.zip", KITTI_LABEL_HASH)
    rows = tracking_manifest(root, dataset)
    model_id = protocol["perception"]["detector"]
    cfg = DetectionConfig(
        model_id=model_id,
        kind="image",
        extension="png",
        task="detect",
        device="cuda",
        allow_experimental=True,
        classes=[4, 9],
        confidence=0.1,
    )
    model, weights, taxonomy = resolve_model(root, cfg)
    if model.weight_sha256 != protocol["checkpoints"][model_id]:
        raise ValueError("Reserved KITTI checkpoint changed")
    cache = root / OUT / "cache-kitti.json"
    identity = {
        "lock_sha256": lock,
        "checkpoint_sha256": model.weight_sha256,
        "manifest_sha256": dataset.checksums["manifest"],
    }
    if cache.exists():
        saved = read(cache)
        if saved["identity"] != identity:
            raise ValueError("Reserved cache violates its frozen identity")
        packets = saved["rows"]
    else:
        packets = defaultdict(list)
        with gpu_lease(root, 0):
            predict, runtime = inference_runtime(root, cfg, weights, taxonomy)
            for row in rows:
                image, _ = image_inputs(root / row["path"], row["sha256"])
                detections = predict(image, image.width, image.height)
                packets[row["sequence"]].append(
                    {
                        "frame": row["frame"],
                        "seconds": row["frame"] / 10,
                        "width": image.width,
                        "height": image.height,
                        "boxes": [d.model_dump() for d in detections],
                    }
                )
        write_json(
            cache,
            {
                "identity": identity,
                "runtime": runtime,
                "configuration": cfg.model_dump(),
                "rows": dict(packets),
            },
        )
    labels = defaultdict(dict)
    for row in rows:
        target, ignore = [], []
        for source in row["labels"]:
            box = original_box(source["xyxy"], row["width"], row["height"])
            if box is None:
                continue
            if source["canonical_id"] is None:
                ignore.append(box.model_dump())
            else:
                target.append((source["canonical_id"], source["identity"], box.model_dump(), None))
        labels[row["sequence"]][row["frame"]] = (target, ignore)
    reports = {}
    for key, changes in arms.items():
        aggregate = Counter()
        sequences = {}
        classes = defaultdict(Counter)
        for sequence, clip in packets.items():
            base = protocol["baseline"]
            stats, prediction = replay(
                clip,
                labels[sequence],
                tracking_config(base, changes, None),
                changes.get("sample_hz", base["sample_hz"]),
                changes.get("floor", base["floor"]),
                10,
                "mobile",
                [4, 9],
            )
            export = root / OUT / f"tracks-kitti-{sequence}-{key}.json"
            write_json(export, prediction)
            sequences[sequence] = stats | {"predictions_sha256": sha256(export)}
            aggregate.update(stats["counts"])
            for category, detail in stats["per_class"].items():
                classes[category].update({k: v for k, v in detail.items() if isinstance(v, int)})
        reports[key] = {
            "sequences": sequences,
            "overall": id_scores(aggregate),
            "per_class": {k: id_scores(v) for k, v in classes.items()},
        }
    return reports


def verify_history(root: Path):
    old = (
        root / "artifacts/experiments/kitti-tracking-heldout-coco2017-yolo11n-main/evaluation.json"
    )
    historical = read(old)
    registry = Registry(root)
    model = registry.read("models", historical["model_id"], ModelRecord)
    verify_hash(root / model.weight_path, historical["checkpoint_sha256"])
    panel = registry.read("datasets", PANEL, DatasetRecord)
    assert historical["manifest_sha256"] == panel.checksums["manifest"]
    tracking_manifest(root, panel)
    before = root / STATIONARY_TEST / "scene.json"
    digest = sha256(before)
    scene = AnalysisResult.model_validate_json(before.read_bytes())
    assert scene.status == "completed" and scene.tracking and sha256(before) == digest
    official = read(root / STATIONARY_TEST / "evaluation-accepted.json")
    result = {
        "KITTI_evidence_sha256": sha256(old),
        "tracking": id_scores(historical["metrics"]),
        "stationary": {
            k: official[k]
            for k in (
                "human_count",
                "predicted_count",
                "missed",
                "unmatched_predictions",
                "coverage",
                "rows",
            )
        },
        "old_scene_sha256": digest,
        "old_frames": len(scene.frames),
    }
    write_json(root / OUT / "historical.json", result)
    print("Historical", result["tracking"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = {"development": development, "confirmation": confirm, "historical": verify_history}
    parser.add_argument("operation", choices=commands)
    parser.add_argument("--alignment-correction", action="store_true")
    args = parser.parse_args()
    root = workspace()
    offline_runtime(root)
    if args.alignment_correction:
        if args.operation != "confirmation":
            parser.error("--alignment-correction requires confirmation")
        confirm(root, alignment_correction=True)
    else:
        commands[args.operation](root)
