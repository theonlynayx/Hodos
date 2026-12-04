"""Evaluate frozen SegFormer candidates and seal the independent KITTI comparison."""

import argparse
import json
from importlib import import_module
from pathlib import Path
from time import perf_counter

from PIL import Image

from hodos.gpu_lock import gpu_lease
from hodos.research import (
    DatasetRecord,
    ModelRecord,
    Registry,
    now,
    sha256,
    verify_hash,
    workspace,
    write_json,
)
from hodos.semantic import make_model
from hodos.semantic_data import DATASET, IGNORE, SUPPORTED, read_semantic, semantic_mask
from hodos.semantic_training import SemanticConfig, load_examples, scores_from_confusion

INCUMBENT = "kitti-segformer-b0-main"
WEIGHTED = "kitti-segformer-b0-v0103-transfer"
UNWEIGHTED = "kitti-segformer-b0-v0103-unweighted"
ARMS = (INCUMBENT, WEIGHTED, UNWEIGHTED)
OUTPUT = Path("artifacts/refinement/v0.10.3")
CLASSES = len(SUPPORTED)
SURFACES = ("road", "sidewalk", "fence")


def read(path: Path):
    return json.loads(path.read_bytes())


def confusion(truth, prediction, eligible):
    np = import_module("numpy")
    pairs = CLASSES * truth[eligible].astype("int32") + prediction[eligible]
    return np.bincount(pairs, minlength=CLASSES**2).reshape(CLASSES, CLASSES)


def surface_geometry(truth, prediction, kind: int, tolerance: int = 2):
    cv = import_module("cv2")
    np = import_module("numpy")
    valid = truth != IGNORE
    expected = (truth == kind) & valid
    observed = (prediction == kind) & valid
    kernel = np.ones((3, 3), dtype="uint8")

    def boundary(mask):
        interior = cv.erode((mask | ~valid).astype("uint8"), kernel, borderValue=1)
        return mask & (interior == 0)

    reference_edge, estimated_edge = boundary(expected), boundary(observed)
    hits = []
    for a, b in ((estimated_edge, reference_edge), (reference_edge, estimated_edge)):
        distance = cv.distanceTransform((~b).astype("uint8"), cv.DIST_L2, cv.DIST_MASK_PRECISE)
        hits.extend((int(np.count_nonzero(a & (distance <= tolerance))), int(a.sum())))
    parts, ids, stats, _ = cv.connectedComponentsWithStats(expected.astype("uint8"), connectivity=8)
    small = (ids != 0) & (stats[ids, cv.CC_STAT_AREA] <= 128) if parts > 1 else expected
    narrow = np.zeros_like(expected)
    for row, line in enumerate(expected):
        transitions = np.flatnonzero(np.diff(line, prepend=False, append=False))
        for x1, x2 in transitions.reshape(-1, 2):
            if x2 - x1 <= 8:
                narrow[row, x1:x2] = True
    other_id = 1 - kind
    adjacent = cv.dilate((truth == other_id).astype("uint8"), np.ones((5, 5), dtype="uint8"))
    near = expected & (adjacent > 0) if kind < 2 else expected & False
    wrongly_other = expected & (prediction == other_id) if kind < 2 else expected & False
    return {
        "boundary": hits,
        "small": [int((small & observed).sum()), int(small.sum())],
        "narrow": [int((narrow & observed).sum()), int(narrow.sum())],
        "interface": [int((near & wrongly_other).sum()), int(near.sum())],
        "interior": [int((~near & wrongly_other).sum()), int((expected & ~near).sum())],
    }


def summarize(matrices, geometry):
    np = import_module("numpy")
    overall = scores_from_confusion(np.asarray(matrices).sum(axis=0))
    for name in SURFACES:
        values = {}
        for statistic in ("boundary", "small", "narrow", "interface", "interior"):
            counts = np.sum([row[name][statistic] for row in geometry], axis=0).tolist()
            if statistic == "boundary":
                p = counts[0] / counts[1] if counts[1] else None
                r = counts[2] / counts[3] if counts[3] else None
                values[statistic] = {
                    "precision": p,
                    "recall": r,
                    "f1": (2 * p * r / (p + r) if p + r else 0.0)
                    if p is not None and r is not None
                    else None,
                    "counts": counts,
                }
            else:
                values[statistic] = {
                    "fraction": counts[0] / counts[1] if counts[1] else None,
                    "counts": counts,
                }
        overall["per_class"][name].update(values)
    matrix = overall["confusion_matrix"]
    overall["directional_confusion"] = {
        f"{SUPPORTED[i]}_to_{SUPPORTED[j]}": {
            "pixels": matrix[i][j],
            "ground_truth_pixels": sum(matrix[i]),
            "fraction": matrix[i][j] / sum(matrix[i]) if sum(matrix[i]) else None,
        }
        for i, j in ((0, 1), (1, 0))
    }
    return overall


def score_arm(root: Path, key: str, panel, destination: Path):
    np = import_module("numpy")
    torch = import_module("torch")
    functional = import_module("torch.nn.functional")
    registry = Registry(root)
    record = registry.read("models", key, ModelRecord)
    checkpoint_path = root / record.weight_path
    verify_hash(checkpoint_path, record.weight_sha256)
    config = SemanticConfig(id=key, epochs=30, width=384, height=160, batch=8)
    with gpu_lease(root, 0):
        torch.set_num_threads(min(torch.get_num_threads(), 4))
        model = make_model()
        pack = torch.load(checkpoint_path, map_location="cpu", weights_only=True)
        if pack["input_size"] != [config.width, config.height] or pack["classes"] != list(
            SUPPORTED
        ):
            raise ValueError("Checkpoint violates the frozen grid or taxonomy")
        model.load_state_dict(pack["model"], strict=True)
        model.cuda().eval()
        pixels, labels = load_examples(root, panel, config, torch)
        predictions = []
        with torch.inference_mode():
            model(pixel_values=pixels[: config.batch].cuda())
            torch.cuda.synchronize()
            started = perf_counter()
            for chunk in pixels.split(config.batch):
                logits = model(pixel_values=chunk.cuda()).logits
                estimated = functional.interpolate(
                    logits, (config.height, config.width), mode="bilinear", align_corners=False
                )
                predictions.extend(estimated.argmax(1).to("cpu", dtype=torch.uint8).numpy())
        seconds = perf_counter() - started
    write_json(
        destination.with_suffix(".members.json"),
        [
            {
                "id": row["id"],
                "image_sha256": row["image_sha256"],
                "label_sha256": row["label_sha256"],
            }
            for row in panel
        ],
    )
    np.savez_compressed(destination.with_suffix(".npz"), predictions=np.stack(predictions))
    matrices, geometry = [], []
    for label, estimated in zip(labels.numpy(), predictions, strict=True):
        matrices.append(confusion(label, estimated, label != IGNORE))
        geometry.append(
            {name: surface_geometry(label, estimated, SUPPORTED.index(name)) for name in SURFACES}
        )
    failure_order = sorted(range(len(panel)), key=lambda i: matrices[i][1, 0], reverse=True)
    examples = [
        {
            "id": panel[i]["id"],
            "sidewalk_to_road": int(matrices[i][1, 0]),
            "sidewalk_pixels": int(matrices[i][1].sum()),
        }
        for i in failure_order[:5]
    ]
    return {
        "checkpoint_sha256": record.weight_sha256,
        "checkpoint_epoch": pack["epoch"],
        "predictions_sha256": sha256(destination.with_suffix(".npz")),
        "members_sha256": sha256(destination.with_suffix(".members.json")),
        "overall": summarize(matrices, geometry),
        "failure_cases": examples,
        "scoring_seconds": seconds,
        "images_per_second": len(panel) / seconds,
        "matrices": [m.tolist() for m in matrices],
        "geometry_by_image": geometry,
    }


def paired_intervals(before, after, panel):
    np = import_module("numpy")
    # The existing split uses these connected perceptual groups. Route IDs are unavailable.
    remaining = set(range(len(panel)))
    groups = []
    while remaining:
        group = [min(remaining)]
        remaining.remove(group[0])
        for index in group:
            linked = sorted(
                other
                for other in remaining
                if (panel[index]["dhash"] ^ panel[other]["dhash"]).bit_count() <= 4
            )
            group.extend(linked)
            remaining.difference_update(linked)
        groups.append(group)
    rng = np.random.default_rng(42)
    members = rng.integers(0, len(groups), size=(2000, len(groups)))

    def draw(arm, class_id):
        matrices = np.asarray(arm["matrices"])
        group_counts = np.stack([matrices[group].sum(axis=0) for group in groups])
        totals = group_counts[members].sum(axis=1)
        hits = totals[:, class_id, class_id]
        denom = totals[:, class_id, :].sum(axis=1) + totals[:, :, class_id].sum(axis=1) - hits
        return np.divide(hits, denom, out=np.full(len(hits), np.nan), where=denom > 0)

    return {
        name: {
            "groups": len(groups),
            "samples": 2000,
            "interval": np.nanquantile(draw(after, c) - draw(before, c), [0.025, 0.975]).tolist(),
        }
        for name, c in (("road", 0), ("sidewalk", 1))
    }


def difference(baseline, other):
    base, candidate = baseline["overall"]["per_class"], other["overall"]["per_class"]
    return {name: candidate[name]["iou"] - base[name]["iou"] for name in ("road", "sidewalk")}


def evaluate(root: Path, independent: bool):
    output = root / OUTPUT
    output.mkdir(parents=True, exist_ok=True)
    registry = Registry(root)
    dataset = registry.read("datasets", DATASET, DatasetRecord)
    rows = read_semantic(root, dataset)
    if not independent:
        for row in rows:
            if row["split"] == "test":
                continue
            with Image.open(root / row["original_label"]) as original:
                with Image.open(root / row["label"]) as prepared:
                    if semantic_mask(original, prepared.size).tobytes() != prepared.tobytes():
                        raise ValueError(f"Prepared mask changed for {row['id']}")
    split = "test" if independent else "val"
    panel = [row for row in rows if row["split"] == split]
    destination = output / ("confirmation.json" if independent else "development.json")
    if destination.exists():
        raise FileExistsError(destination)
    development = output / "development.json"
    if independent:
        development_result = read(development)
        nominee = development_result["nominee"] or development_result["exploratory_candidate"]
        if nominee not in (WEIGHTED, UNWEIGHTED):
            raise ValueError("The frozen development candidate is invalid")
        ids = (INCUMBENT, str(nominee))
    else:
        nominee = None
        ids = ARMS
    records = {key: registry.read("models", key, ModelRecord) for key in ids}
    protocol = {
        "manifest_sha256": dataset.checksums["manifest"],
        "split": split,
        "checkpoint_sha256": {key: row.weight_sha256 for key, row in records.items()},
        "grid": [384, 160],
        "tol_px": 2,
        "batch": 8,
        "ignore": IGNORE,
        "image_ids": [row["id"] for row in panel],
        "bootstrap": [42, 2000],
    }
    if independent:
        protocol["development_sha256"] = sha256(development)
        plan = output / "confirmation-lock.json"
        if plan.exists():
            if read(plan)["protocol"] != protocol:
                raise ValueError("The independent protocol is already sealed")
        else:
            write_json(plan, {"frozen_at": now(), "protocol": protocol})
    results = {}
    for key in ids:
        result = score_arm(root, key, panel, output / f"{split}-{key}.json")
        if result["checkpoint_sha256"] != records[key].weight_sha256:
            raise ValueError("Checkpoint changed after protocol verification")
        results[key] = result
        print(
            key,
            {
                "road_iou": result["overall"]["per_class"]["road"]["iou"],
                "sidewalk_iou": result["overall"]["per_class"]["sidewalk"]["iou"],
            },
            flush=True,
        )
    base = results[INCUMBENT]
    changes = {key: difference(base, result) for key, result in results.items() if key != INCUMBENT}
    intervals = {key: paired_intervals(base, results[key], panel) for key in changes}
    report = {"protocol": protocol, "results": results, "changes": changes, "intervals": intervals}
    if independent:
        assert nominee is not None
        support = (
            intervals[nominee]["sidewalk"]["interval"][0] > 0 and changes[nominee]["road"] >= -0.02
        )
        report.update(
            confirmation_support=support,
            nominated_on_development=read(development)["nominee"],
            preferred_model=INCUMBENT,
            pending_approval=support and read(development)["nominee"] is not None,
        )
    else:
        favored = sorted(changes, key=lambda key: (-changes[key]["sidewalk"], key))
        eligible = [
            key
            for key in favored
            if changes[key]["sidewalk"] >= 0.05 and changes[key]["road"] >= -0.02
        ]
        report.update(nominee=eligible[0] if eligible else None, exploratory_candidate=favored[0])
        report["weighting_contrast"] = {
            "weighted_minus_unweighted": difference(results[UNWEIGHTED], results[WEIGHTED]),
            "intervals": paired_intervals(results[UNWEIGHTED], results[WEIGHTED], panel),
        }
    if independent:
        assert nominee is not None
        candidate = records[nominee]
        metrics = results[nominee]["overall"]
        candidate.metrics.update(
            test_road_iou=metrics["per_class"]["road"]["iou"],
            test_sidewalk_iou=metrics["per_class"]["sidewalk"]["iou"],
            test_mean_iou=metrics["mean_iou"],
            test_pixel_accuracy=metrics["pixel_accuracy"],
        )
        registry.put("models", candidate)
    write_json(destination, report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("panel", choices=("development", "confirmation"))
    import_module("cv2").setNumThreads(2)
    evaluate(workspace(), parser.parse_args().panel == "confirmation")
