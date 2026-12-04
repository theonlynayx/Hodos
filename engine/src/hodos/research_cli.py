"""Command line entry points for local dataset and YOLO11 research."""

import argparse
import json
from pathlib import Path

from pydantic import BaseModel

from hodos.datasets import acquire_coco_annotations, import_bdd, prepare, validate
from hodos.public_data import verify_kitti
from hodos.research import DatasetRecord, ExperimentRecord, Registry, workspace
from hodos.semantic_data import DATASET as SEMANTIC_DATASET
from hodos.semantic_data import read_semantic
from hodos.tracking_eval import PANEL as TRACKING_PANEL
from hodos.tracking_eval import tracking_manifest
from hodos.training import YOLO_ARCHITECTURES, TrainingConfig, evaluate, register_reference, train


def run(arguments: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="hodos research")
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("list")
    listing.add_argument("kind", choices=("datasets", "models", "experiments"))
    commands.add_parser("acquire")
    bdd = commands.add_parser("import-bdd")
    bdd.add_argument("images", type=Path)
    bdd.add_argument("labels", type=Path)
    prep = commands.add_parser("prepare", help="Select, acquire, convert and validate a subset")
    prep.add_argument("id")
    prep.add_argument("--source", choices=("coco2017", "bdd100k"), default="coco2017")
    prep.add_argument("--train", type=int, required=True)
    prep.add_argument("--val", type=int, required=True)
    prep.add_argument("--seed", type=int, default=42)
    prep.add_argument("--workers", type=int, default=16)
    prep.add_argument("--dry-run", action="store_true")
    verify = commands.add_parser("validate")
    verify.add_argument("id")
    reference = commands.add_parser("register-reference")
    reference.add_argument("architecture", choices=sorted(YOLO_ARCHITECTURES))
    reference.add_argument("sha256")
    training = commands.add_parser("train")
    training.add_argument("config", type=Path)
    training.add_argument("--probe-stop-after", type=int)
    evaluation = commands.add_parser("evaluate")
    evaluation.add_argument("config", type=Path)
    evaluation.add_argument("model")
    evaluation.add_argument("--save-detections", action="store_true")
    resume = commands.add_parser("resume")
    resume.add_argument("id")
    args = parser.parse_args(arguments)
    root = workspace()
    registry = Registry(root)
    match args.command:
        case "list":
            result = [record.model_dump(mode="json") for record in registry.listing(args.kind)]
        case "acquire":
            result = {"archive": str(acquire_coco_annotations(root).relative_to(root))}
        case "import-bdd":
            result = import_bdd(root, args.images, args.labels)
        case "prepare":
            result = prepare(
                root,
                args.id,
                args.source,
                (args.train, args.val),
                args.seed,
                args.workers,
                args.dry_run,
            )
        case "validate":
            if args.id == "kitti-road-independent":
                result = verify_kitti(root)
            else:
                dataset = registry.read("datasets", args.id, DatasetRecord)
                if args.id == SEMANTIC_DATASET:
                    read_semantic(root, dataset)
                    result = dataset.splits
                elif args.id == TRACKING_PANEL:
                    tracking_manifest(root, dataset)
                    result = dataset.splits
                else:
                    result = validate(root, dataset)
        case "register-reference":
            result = register_reference(root, args.architecture, args.sha256)
        case "train":
            result = train(
                root,
                TrainingConfig.model_validate_json(args.config.read_bytes()),
                stop_after=args.probe_stop_after,
            )
        case "evaluate":
            result = evaluate(
                root,
                TrainingConfig.model_validate_json(args.config.read_bytes()),
                args.model,
                save_detections=args.save_detections,
            )
        case "resume":
            previous = registry.read("experiments", args.id, ExperimentRecord)
            result = train(root, TrainingConfig.model_validate(previous.configuration), resume=True)
        case _:
            raise ValueError("Unrecognized research command")
    if isinstance(result, BaseModel):
        result = result.model_dump(mode="json")
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0
