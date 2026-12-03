"""Build and audit the Jinju geographic demonstration from public OSM data."""

import argparse
import hashlib
import json
from pathlib import Path
from unittest.mock import patch

from fastapi.encoders import jsonable_encoder
from shapely.geometry import LineString, Point, Polygon

from hodos.api.geography import summary_csv
from hodos.geo_store import GeographyStore
from hodos.geography import SiteInput, metric_buffer
from hodos.research import now, workspace, write_json

OSM_SCHOOL = "https://api.openstreetmap.org/api/0.6/way/460155799/full.json"
OFFICIAL = "https://jinju-p.gne.go.kr/jinju-p/main.do"


def run(root: Path, refresh: bool):
    store = GeographyStore(root)
    evidence = store.base / "verification"
    evidence.mkdir(exist_ok=True)
    source = (evidence / "jinju-school-osm.json").read_bytes()
    rows = json.loads(source)["elements"]
    school = next(
        row for row in rows if row["type"] == "way" and row["id"] == 460155799
    )
    assert (
        school["tags"]["name"] == "진주초등학교"
        and school["tags"]["amenity"] == "school"
    )
    nodes = {
        row["id"]: (row["lon"], row["lat"]) for row in rows if row["type"] == "node"
    }
    campus = Polygon([nodes[key] for key in school["nodes"]])
    assert campus.is_valid
    point = campus.representative_point()
    assert campus.covers(point)
    site = store.new_site(
        SiteInput(
            label="Jinju Elementary School · 진주초등학교",
            country="KR",
            coordinates=(round(point.x, 6), round(point.y, 6)),
            radius_m=500,
            method="manual",
            confirmed=True,
            geographic_demo=True,
            source=f"{OFFICIAL} · {OSM_SCHOOL} · operator-verified campus reference point",
        )
    )
    network, result = store.acquire(site, refresh=refresh)
    assert network.segments
    raw_network = json.loads(store.get("network-raw", network.raw_sha256)).encode()
    assert hashlib.sha256(raw_network).hexdigest() == network.raw_sha256
    (evidence / "jinju-overpass-source.json").write_bytes(raw_network)
    with patch(
        "hodos.geo_store.request_json", side_effect=OSError("test offline mode")
    ) as provider:
        cached, status = store.acquire(site)
        assert provider.call_count == 0
        assert status == "cached" and cached == network
        fallback, fallback_status = store.acquire(site, refresh=True)
        assert provider.call_count == 2 and fallback_status == "offline_fallback"
        assert fallback.id == cached.id
    area, forward, reverse = metric_buffer(site)
    origin = Point(*forward.transform(*site.coordinates))
    assert abs(area.area - 785398.1633974483) < 100
    assert (
        abs(
            Point(*forward.transform(*reverse.transform(*origin.coords[0]))).distance(
                origin
            )
        )
        < 0.01
    )
    for segment in network.segments:
        line = LineString([forward.transform(*point) for point in segment.coordinates])
        assert area.buffer(0.02).covers(line) and line.is_valid
        assert abs(line.length - segment.length_m) < 0.1
    state = store.state(site)
    exported = jsonable_encoder(state)
    assert Polygon(
        exported["area"]["features"][1]["geometry"]["coordinates"][0]
    ).is_valid
    assert len({row.id for row in network.segments}) == len(network.segments)
    assert all(row.srri is None for row in state["segments"])
    for layer in ("area", "roads", "assessments"):
        write_json(evidence / f"jinju-{layer}.geojson", exported[layer])
    write_json(
        evidence / "jinju-project.json",
        exported | {"network_history": [network.model_dump(mode="json")]},
    )
    (evidence / "jinju-segments.csv").write_text(
        summary_csv(state["segments"]), encoding="utf-8"
    )
    info = {
        "site_id": site.id,
        "snapshot_id": network.id,
        "location": site.coordinates,
        "official_school": OFFICIAL,
        "osm_school": OSM_SCHOOL,
        "osm_school_sha256": hashlib.sha256(source).hexdigest(),
        "metric_crs": site.metric_crs,
        "area_m2": site.area_m2,
        "radius_m": site.radius_m,
        "provider": network.source,
        "network_sha256": network.raw_sha256,
        "acquired_at": network.acquired_at,
        "ways": network.ways_seen,
        "skipped": network.skipped_ways,
        "segments": len(network.segments),
        "crossings": len(network.crossings),
        "provider_bytes": len(raw_network),
        "length_m": sum(row.length_m for row in network.segments),
        "status": result,
        "cache_reused": True,
        "offline_fallback": True,
        "site_origin": "point selected within the published campus polygon",
        "checked_at": now(),
    }
    write_json(evidence / "jinju-summary.json", info)
    print(json.dumps(info, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    run(workspace(), args.refresh)
