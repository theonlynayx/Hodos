"""Compact projections of the sealed historical evaluation panels."""

import json
import math
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel


class RefinementPanel(BaseModel):
    id: str
    source: str
    family: Literal["detect", "instance", "semantic", "track"]
    rows: dict[str, dict[str, float]]


PANEL_SOURCES: tuple[tuple[str, Literal["detect", "instance", "semantic", "track"], str], ...] = (
    ("composition", "detect", "v0.10.1/development-final.json"),
    ("resolution", "instance", "v0.10.2/development.json"),
    ("representation", "instance", "v0.10.2/representation.json"),
    ("semanticDevelopment", "semantic", "v0.10.3/development.json"),
    ("semanticConfirmation", "semantic", "v0.10.3/confirmation.json"),
    ("trackingDevelopment", "track", "v0.10.4/development.json"),
    ("trackingConfirmation", "track", "v0.10.4/confirmation.json"),
)


def mapping(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def metrics(values: dict) -> dict[str, float]:
    return {
        key: value
        for key, value in values.items()
        if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    }


def by_size(arm: dict) -> dict:
    output = {}
    for size in ("small", "medium", "large"):
        output[f"box_{size}"] = mapping(arm.get("macro_box_ap50_95_by_size")).get(size)
        output[f"mask_{size}"] = mapping(arm.get("macro_mask_ap50_95_by_size")).get(size)
    return output


def panel_values(panel: str, arm: dict) -> dict[str, float]:
    if panel == "composition":
        sizes = mapping(arm.get("macro_by_size"))
        classes = mapping(arm.get("by_class"))
        return metrics(
            {
                **{
                    f"box_{size}": mapping(sizes.get(size)).get("AP50_95")
                    for size in ("small", "medium", "large")
                },
                **{
                    f"AP50–95 · {name}": mapping(mapping(data).get("all")).get("AP50_95")
                    for name, data in classes.items()
                },
            }
        )
    if panel in ("resolution", "representation"):
        quality = mapping(arm.get("original_annotations")) if panel == "resolution" else arm
        person = mapping(mapping(quality.get("classes")).get("person"))
        return metrics(
            by_size(quality)
            | {
                "person_boundary_f1": person.get("matched_boundary_f1"),
                "person_boundary_matches": person.get("matched_boundary_count"),
                "mask_ap": mapping(quality.get("macro_mask_ap50_95_by_size")).get("all"),
            }
        )
    overall = mapping(arm.get("overall"))
    if panel.startswith("semantic"):
        classes = mapping(overall.get("per_class"))
        sidewalk = mapping(classes.get("sidewalk"))
        confusion = mapping(overall.get("directional_confusion"))
        return metrics(
            {
                "mean_iou": overall.get("mean_iou"),
                "pixel_accuracy": overall.get("pixel_accuracy"),
                "road_iou": mapping(classes.get("road")).get("iou"),
                "sidewalk_iou": sidewalk.get("iou"),
                "sidewalk_boundary_f1": mapping(sidewalk.get("boundary")).get("f1"),
                "sidewalk_to_road": mapping(confusion.get("sidewalk_to_road")).get("fraction"),
                "road_to_sidewalk": mapping(confusion.get("road_to_sidewalk")).get("fraction"),
            }
        )
    passage = mapping(arm.get("passage"))
    return metrics(
        {key: overall.get(key) for key in ("idf1", "id_switches", "fragmentations")}
        | {
            key: passage.get(key)
            for key in ("event_f1", "directional_mae", "coverage", "eligible_seconds")
        }
        | {"tracking_hz": arm.get("tracking_hz")}
    )


@lru_cache(maxsize=14)
def read_panel(path: Path, size: int, modified: int, panel: str) -> dict[str, dict[str, float]]:
    if size > 36 * 1024**2:
        return {}
    try:
        with path.open("rb") as handle:
            data = mapping(json.loads(handle.read(size + 1)))
    except (OSError, ValueError):
        return {}
    if panel == "representation":
        arms = {key: data.get(key) for key in ("legacy", "raster")}
    else:
        key = {"composition": "diagnostics", "trackingConfirmation": "stationary"}.get(
            panel, "results"
        )
        arms = mapping(data.get(key))
    return {
        name: values for name, row in arms.items() if (values := panel_values(panel, mapping(row)))
    }


def refinement_panels(root: Path) -> list[RefinementPanel]:
    panels = []
    for name, family, relative in PANEL_SOURCES:
        source = f"artifacts/refinement/{relative}"
        path = root / source
        try:
            info = path.stat()
        except OSError:
            continue
        rows = read_panel(path, info.st_size, info.st_mtime_ns, name)
        if len(rows) >= 2:
            panels.append(RefinementPanel(id=name, source=source, family=family, rows=rows))
    return panels
