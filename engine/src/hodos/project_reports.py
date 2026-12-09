"""Research exports from the selected project and its saved evidence."""

import csv
import io
import json

from fastapi.encoders import jsonable_encoder

from hodos.geo_store import GeographyStore
from hodos.geography import fingerprint
from hodos.project_archive import record_export
from hodos.projects import Project
from hodos.research import now


def export_report(project: Project, geography: GeographyStore, kind: str) -> tuple[bytes, str]:
    sites = []
    for site in geography.sites():
        current = geography.network(site)
        view = geography.state(site)
        sites.append(
            {
                "site": site,
                "selected_snapshot": current.id if current else None,
                "network_history": [
                    {
                        "id": network.id,
                        "source": network.source,
                        "source_sha256": network.raw_sha256,
                        "osm_timestamp": network.osm_timestamp,
                        "license": network.license,
                        "attribution": network.attribution,
                        "segmentation": network.segmentation,
                        "segments": len(network.segments),
                        "length_m": sum(segment.length_m for segment in network.segments),
                    }
                    for network in geography.networks(site)
                ],
                "segment_assessments": view["segments"],
                "observations": geography.observations(site),
            }
        )
    with project.connect(True) as db:
        data = {
            "schema_version": 1,
            "project": project.manifest,
            "metadata": project.metadata(),
            "sites": sites,
            "media": [
                item.model_dump(exclude={"location"}) | {"state": project.media_state(item)}
                for item in project.media()
            ],
            "analyses": [
                json.loads(payload) | {"result_sha256": checksum, "media_id": media_id}
                for payload, checksum, media_id in db.execute(
                    "SELECT j.payload,a.result_sha256,a.media_id FROM jobs AS j "
                    "JOIN analyses AS a ON a.id=j.id ORDER BY j.id"
                )
            ],
            "analytics": [
                json.loads(payload)
                for (payload,) in db.execute("SELECT payload FROM analytics ORDER BY id")
            ],
            "assessments": [
                json.loads(payload)
                for (payload,) in db.execute("SELECT payload FROM assessments ORDER BY id")
            ],
            "recommendations": [
                json.loads(payload)
                for (payload,) in db.execute("SELECT payload FROM recommendations ORDER BY id")
            ],
            "limitations": [
                "SRRI measures relative intervention priority. DQI summarizes evidence quality.",
                "Unknown indicators and uncovered segments retain their missing states.",
                "Public demo media require location provenance before use as local evidence.",
                "Geographic network metadata describe the mapped network and may be incomplete.",
                "Recommendations are screening outputs for human review.",
            ],
        }
    data = jsonable_encoder(data)
    simulated = project.manifest.kind == "simulation"
    if simulated:
        data["limitations"].insert(
            0, "Simulated placements and territorial results do not describe conditions in Jinju."
        )
    if project.manifest.kind == "synthetic":
        data["limitations"].insert(
            0, "Synthetic verification evidence. Exclude from field research."
        )
    config = fingerprint(data)
    data.update(generated_at=now(), configuration_id=config)
    if kind == "json":
        return json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False).encode(), config
    if kind == "csv":
        out = io.StringIO(newline="")
        writer = csv.writer(out)
        writer.writerow(
            [
                "generated_at",
                "configuration_id",
                "project_kind",
                "kind",
                "id",
                "state",
                "srri",
                "srri_lower",
                "srri_upper",
                "dqi",
                "dqi_lower",
                "dqi_upper",
                "detail_json",
            ]
        )
        prefix = (data["generated_at"], config, project.manifest.kind)
        for key in ("media", "analyses", "analytics", "assessments", "recommendations"):
            for row in data[key]:
                srri = row.get("srri", {})
                dqi = row.get("dqi", {})
                writer.writerow(
                    (
                        *prefix,
                        key,
                        row.get("id", row.get("source_analysis_id")),
                        row.get("status", row.get("state", srri.get("state"))),
                        *(srri.get(field) for field in ("value", "lower", "upper")),
                        *(dqi.get(field) for field in ("value", "lower", "upper")),
                        json.dumps(row, ensure_ascii=False),
                    )
                )
        for site in data["sites"]:
            for row in site["segment_assessments"]:
                writer.writerow(
                    (
                        *prefix,
                        "segment",
                        row["segment_id"],
                        row["state"],
                        row["srri"],
                        *(row["srri_bounds"] or (None, None)),
                        row["dqi"],
                        *(row["dqi_bounds"] or (None, None)),
                        json.dumps(row, ensure_ascii=False),
                    )
                )
        return out.getvalue().encode(), config
    lines = [
        "# Hodos research summary",
        "",
        f"Generated {data['generated_at']}",
        f"Configuration `{config}`",
        "",
        data["metadata"]["name"].replace("\n", " "),
        "",
        data["metadata"]["description"],
        f"Project type: {project.manifest.kind}",
        "",
        "## Evidence inventory",
        "",
    ]
    lines.extend(
        f"- {len(data[key])} {key}"
        for key in ("sites", "media", "analyses", "analytics", "assessments", "recommendations")
    )
    lines += ["", "## Geographic coverage", ""]
    for item in data["sites"]:
        site = item["site"]
        observed = sum(
            bool(row["simulated_observations"] if simulated else row["observations"])
            for row in item["segment_assessments"]
        )
        label = "Simulated placement coverage" if simulated else "Confirmed observation coverage"
        lines.append(
            f"- {site['label']} ({site['radius_m']} m radius). {label} "
            f"{observed}/{len(item['segment_assessments'])} segments. Source {site['source']}."
        )
    lines += ["", "## Saved assessments", ""]
    for report in data["assessments"]:
        lines.append(
            f"- `{report['id']}` | SRRI {score(report['srri'])} | DQI "
            f"{score(report['dqi'])} | {report['methodology']}."
        )
    lines += ["", "## Recommendations", ""]
    for row in data["recommendations"]:
        lines.append(
            f"- `{row['segment_id']}` | {row['rule']} | {row['state']} | "
            f"Source assessments {', '.join(row['assessments']) or 'none'}."
        )
    lines += ["", "## Scientific limitations", "", *(f"- {line}" for line in data["limitations"])]
    return ("\n".join(lines) + "\n").encode(), config


def score(value: dict) -> str:
    return f"{value['state']} [{value['lower']:.1f}, {value['upper']:.1f}]"


def save_report(project: Project, geography: GeographyStore, kind: str):
    from hashlib import sha256 as hash_bytes

    data, identity = export_report(project, geography, kind)
    record_export(project, f"research_{kind}", hash_bytes(data).hexdigest())
    return data, identity
