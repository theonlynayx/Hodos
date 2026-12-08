"""Create a separate portable study with fictional placements of saved road scenes."""

import argparse
import json
import shutil
from collections import Counter
from pathlib import Path

from fastapi.encoders import jsonable_encoder
from shapely.geometry import LineString, Point

from hodos.analysis_jobs import AnalysisJobs
from hodos.analytics import calculate
from hodos.assessment import AssessmentConfig, assess
from hodos.detection_types import AnalysisResult
from hodos.geo_assessment import AssociationInput, Observation, check_association
from hodos.geo_store import GeographyStore
from hodos.geography import fingerprint
from hodos.project_archive import restore_archive, write_archive
from hodos.project_reports import save_report
from hodos.projects import Metadata, Project
from hodos.recommendations import assess_site
from hodos.research import now, sha256, write_json


def classify(asset: dict) -> str:
    description = f"{asset['id']} {asset['title']} {asset.get('category', '')}".lower()
    if any(
        term in description
        for term in ("cross", "signal", "intersection", "roundabout")
    ):
        return "junction"
    if any(
        term in description for term in ("pedestrian", "cycle", "bicycle", "sidewalk")
    ):
        return "pedestrian"
    return "traffic"


def placement(asset: dict, network, assigned: dict[str, int], reuse: bool):
    category = classify(asset)
    crossings = (
        [Point(row.coordinates) for row in network.crossings]
        if category == "junction"
        else []
    )

    def rank(segment):
        highway = segment.osm_tags.get("highway", "")
        matches = (
            highway.endswith("_link") or highway in {"primary", "secondary", "tertiary"}
            if category == "junction"
            else highway in {"footway", "cycleway", "pedestrian", "residential"}
            if category == "pedestrian"
            else highway in {"residential", "tertiary", "secondary", "primary"}
        )
        line = LineString(segment.coordinates)
        crossing = min((line.distance(point) for point in crossings), default=0.0)
        return (
            not matches,
            assigned.get(segment.id, 0),
            crossing,
            fingerprint([asset["id"], segment.id]),
        )

    options = [row for row in network.segments if (row.id in assigned) == reuse]
    segment = min(options, key=rank)
    point = LineString(segment.coordinates).interpolate(0.5, normalized=True)
    return segment, (point.x, point.y), category


def build(base: Path, benchmark_dir: Path, jinju_dir: Path) -> dict:
    if shutil.disk_usage(base.parent).free < 42 * 1024**3:
        raise ValueError("Preserve 40 GiB free storage")
    base.mkdir(exist_ok=True)
    root = Path.cwd()
    original = Project.open(jinju_dir)
    benchmark = Project.open(benchmark_dir / "Urban-Road-Safety-Demonstration")
    source = GeographyStore(root, original.db)
    (site,) = source.sites()
    source_jobs = AnalysisJobs(root, benchmark)
    path = base / "Jinju-School-Safety-Simulation"
    project = (
        Project.open(path)
        if path.exists()
        else Project.create(
            path,
            Metadata(
                name="Hodos — Jinju School Safety Simulation",
                description="Software demonstration with fictional placements of public benchmark footage. "
                "The Jinju school, road network and offline map are real. Source imagery does not describe local conditions.",
            ),
            "simulation",
        )
    )
    if project.manifest.kind != "simulation":
        raise ValueError("Simulation project required")
    project.adopt_site(source, site.id)
    store = GeographyStore(root, project.db, kind=project.manifest.kind)
    network = store.network(site)
    assert network and len(network.segments) == 370 and store.map_context(site)
    inventory = json.loads(
        (benchmark_dir / "media-inventory.json").read_text(encoding="utf-8")
    )
    assets = sorted(
        inventory,
        key=lambda row: (
            row["camera_mode"] != "stationary",
            row["kind"] != "video",
            row["id"],
        ),
    )
    saved_media = {row.id: row for row in benchmark.media()}
    placed = []
    assigned: dict[str, int] = {}
    for index, item in enumerate(assets):
        media = saved_media[item["project_media_id"]]
        media_path = benchmark.media_path(media)
        assert media_path and sha256(media_path) == media.sha256 == item["sha256"]
        # Import via the original named source to retain filenames. Verify the archive's embedded bytes too.
        named_path = Path(item["path"])
        assert sha256(named_path) == media.sha256
        imported, _ = project.import_media(named_path, True, media.source)
        assert imported.name == media.name
        previous = json.loads(
            (benchmark_dir / "results" / (item["id"] + ".json")).read_text(
                encoding="utf-8"
            )
        )
        job = project.adopt(source_jobs, previous["analysis_id"])
        result = AnalysisResult.model_validate_json(
            project.result_path(job.id).read_bytes()
        )
        assert result.source and result.source.sha256 == media.sha256
        analytics = calculate(result)
        if index >= 64:
            project.save_products(analytics, assess(analytics, AssessmentConfig()))
            continue
        segment, point, category = placement(item, network, assigned, index >= 48)
        assigned[segment.id] = assigned.get(segment.id, 0) + 1
        options = AssociationInput(
            analysis_id=job.id,
            method="simulated",
            point=point,
            snapshot_id=network.id,
            segment_ids=[segment.id],
            reference="Fictional playback placement. Original source: "
            + item["source_url"],
            context="Urban demonstration placement: " + category,
        )
        point = check_association(options, site, network, None, simulated=True)
        report = assess(analytics, options.configuration)
        observation = Observation(
            id=fingerprint([site.id, options.model_dump(mode="json")])[:32],
            site_id=site.id,
            snapshot_id=network.id,
            segment_ids=options.segment_ids,
            method="simulated",
            point=point,
            reference=options.reference,
            confirmed=False,
            location_quality="simulated",
            context=options.context,
            captured_at=None,
            recorded_at=now(),
            source_sha256=media.sha256,
            media_seconds=result.source.duration_seconds,
            class_scope=analytics.source_class_ids,
            sample_hz=analytics.configuration.get("sample_hz"),
            assessment=report,
        )
        project.save_products(analytics, report, observation)
        placed.append(
            dict(
                observation=observation.id,
                asset=item["id"],
                segment=segment.id,
                original_geography=item["geography"],
                category=category,
                point=point,
            )
        )
    recommendations = assess_site(project, store, site.id, network.id)
    write_json(base / "placements.json", placed)
    write_json(base / "site-assessment.json", jsonable_encoder(recommendations))
    for kind in ("json", "csv", "md"):
        (base / f"research-summary.{kind}").write_bytes(
            save_report(project, store, kind)[0]
        )
    project.verify()
    archive = write_archive(project, include_embedded=True)
    restored = restore_archive(archive, base / "offline-restore")
    restored.verify()
    assert restored.manifest.kind == "simulation"
    assert all(restored.media_state(media) == "verified" for media in restored.media())
    restored_store = GeographyStore(root, restored.db, kind=restored.manifest.kind)
    assert len(restored_store.observations(site)) == len(placed)
    report = dict(
        project=str(path / "project.hodos"),
        archive=str(archive),
        archive_sha256=sha256(archive),
        restored=str(restored.path / "project.hodos"),
        media=len(restored.media()),
        placements=len(placed),
        coverage=recommendations["coverage"],
        recommendations=len(recommendations["recommendations"]),
        categories=dict(
            Counter(row.category for row in recommendations["recommendations"])
        ),
    )
    write_json(base / "verification.json", report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("benchmark", type=Path)
    parser.add_argument("jinju", type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            build(
                args.output.resolve(), args.benchmark.resolve(), args.jinju.resolve()
            ),
            indent=2,
        )
    )
