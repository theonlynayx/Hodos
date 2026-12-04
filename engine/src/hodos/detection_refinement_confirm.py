"""Lock a development decision before a single independent KITTI comparison."""

import json
from pathlib import Path

from hodos.detection_refinement_eval import CANDIDATE, INCUMBENT
from hodos.independent_eval import evaluate_public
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


def confirm(root: Path):
    out = root / "artifacts/refinement/v0.10.1"
    decision = out / "development-final.json"
    development = json.loads(decision.read_bytes())
    registry = Registry(root)
    dataset = registry.read("datasets", "kitti-road-independent", DatasetRecord)
    panel = root / dataset.local_paths["manifest"]
    panel_hash = verify_hash(panel, dataset.checksums["manifest"])
    frozen = out / "confirmation-lock.json"
    records = {
        model: registry.read("models", model, ModelRecord) for model in (INCUMBENT, CANDIDATE)
    }
    for key, model in records.items():
        if development["models"][key]["checkpoint_sha256"] != model.weight_sha256:
            raise ValueError("A selected checkpoint changed after development")
    confidence = {INCUMBENT: 0.25, CANDIDATE: development["candidate_confirmation_confidence"]}
    plan = {
        "development_sha256": sha256(decision),
        "panel_sha256": panel_hash,
        "candidate_nominated": development["candidate_nominated"],
        "purpose": development["confirmation_reason"],
        "checkpoint_sha256": {key: model.weight_sha256 for key, model in records.items()},
        "classes": ["car", "truck"],
        "confidence": confidence,
        "evaluation": {
            "image_size": 640,
            "nms_iou": 0.7,
            "score_floor": 0.001,
            "matching_iou": 0.5,
        },
    }
    if frozen.is_file():
        previous = json.loads(frozen.read_bytes())
        if plan != previous["plan"]:
            raise ValueError("The independent confirmation protocol is already sealed")
    else:
        write_json(frozen, {"frozen_at": now(), "plan": plan})
    details = {}
    for model, name in ((INCUMBENT, "v0101-kitti-incumbent"), (CANDIDATE, "v0101-kitti-candidate")):
        evidence = root / "artifacts/experiments" / name / "evaluation.json"
        if not evidence.is_file():
            evaluate_public(
                root,
                model,
                "cuda",
                output_id=name,
                operating_point=confidence[model],
                record_model=model == CANDIDATE,
            )
        result = json.loads(evidence.read_bytes())
        if (
            result["checkpoint_sha256"] != records[model].weight_sha256
            or result["manifest_sha256"] != panel_hash
            or result["operating_confidence"] != confidence[model]
            or set(result["per_class"]) != set(plan["classes"])
        ):
            raise ValueError("Independent evidence does not match the sealed protocol")
        details[model] = {
            "report_sha256": sha256(evidence),
            "predictions_sha256": sha256(evidence.with_name("predictions.json")),
            "macro": result["macro"],
            "per_class": result["per_class"],
        }
    report = {
        "lock_sha256": sha256(frozen),
        "results": details,
        "preferred_model": INCUMBENT,
        "selection": (
            "development_criteria_failed"
            if not development["candidate_nominated"]
            else "independent_person_and_minority_confirmation_unavailable"
        ),
        "scope_limit": "KITTI covers car and truck. Vulnerable classes remain unconfirmed.",
    }
    destination = out / "confirmation.json"
    if destination.is_file():
        if json.loads(destination.read_bytes()) != report:
            raise ValueError("Compiled confirmation no longer matches preserved evidence")
    else:
        write_json(destination, report)
    print(
        json.dumps(
            {
                "selection": report["selection"],
                "preferred_model": report["preferred_model"],
                "macro": {name: score["macro"] for name, score in details.items()},
            }
        )
    )


if __name__ == "__main__":
    confirm(workspace())
