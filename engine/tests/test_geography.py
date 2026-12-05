import io
import json
from datetime import UTC, datetime, timedelta
from email.message import Message
from urllib.error import HTTPError

import pytest
from PIL import Image, TiffImagePlugin
from pydantic import ValidationError
from shapely.geometry import LineString, Point, Polygon
from test_assessment import complete, example

from hodos.assessment import assess
from hodos.geo_assessment import (
    AssociationInput,
    Observation,
    aggregate,
    check_association,
    compare,
)
from hodos.geo_store import GeographyStore, photo_location
from hodos.geography import (
    GeographicError,
    SiteInput,
    build_site,
    metric_buffer,
    segment_network,
    transformers,
)

STAMP = "2026-12-03T13:00:00+00:00"
KEY = "a" * 32


def options(**updates):
    return SiteInput.model_validate(
        {
            "label": "GIS fixture",
            "country": "KR",
            "coordinates": [128.078513, 35.192736],
            "source": "synthetic fixture",
            "confirmed": True,
        }
        | updates
    )


def sample(site):
    _, forward, back = metric_buffer(site)
    e, n = forward.transform(*site.coordinates)

    def way(identifier, nodes, projected, tags):
        return {
            "id": identifier,
            "type": "way",
            "version": 1,
            "nodes": nodes,
            "geometry": [
                dict(zip(("lon", "lat"), back.transform(e + x, n + y), strict=True))
                for x, y in projected
            ],
            "tags": tags,
        }

    return {
        "osm3s": {"timestamp_osm_base": STAMP},
        "elements": [
            way(
                5,
                [3, 10, 4],
                [(-650, 0), (0, 0), (620, 0)],
                {"highway": "residential", "sidewalk": "right"},
            ),
            way(6, [10, 9], [(0, 0), (0, 300)], {"highway": "footway"}),
            way(7, [20, 21], [(-200, 200), (160, -160)], {"highway": "service", "bridge": "yes"}),
            {
                "id": 8,
                "type": "way",
                "nodes": [1, 2],
                "geometry": [None],
                "tags": {"highway": "service"},
            },
            {
                "id": 9,
                "type": "node",
                "lat": site.coordinates[1],
                "lon": site.coordinates[0],
                "tags": {"highway": "crossing", "crossing": "unmarked"},
            },
        ],
    }


def network_for(site):
    return segment_network(site, sample(site), "fixture", STAMP, "test")


def test_projected_buffer_axis_order_and_worldwide_fallback():
    forward, reverse = transformers("EPSG:5179")
    assert forward.transform(127.5, 38) == pytest.approx((1000000, 2000000), abs=0.01)
    assert reverse.transform(*forward.transform(128.078513, 35.192736)) == pytest.approx(
        (128.078513, 35.192736)
    )
    site = build_site(options(), STAMP)
    assert Polygon(site.boundary).is_valid and site.boundary[0] == site.boundary[-1]
    metric, forward, _ = metric_buffer(site)
    assert site.area_m2 == pytest.approx(785319.31, abs=0.02)
    assert Point(*forward.transform(*site.coordinates)).distance(metric.boundary) == pytest.approx(
        500, abs=0.05
    )
    remote = build_site(options(country="US", coordinates=(-74, 40.7), radius_m=1000), STAMP)
    assert "+proj=aeqd" in remote.metric_crs
    assert remote.area_m2 == pytest.approx(4 * site.area_m2)
    with pytest.raises(ValidationError):
        options(coordinates=(128, 100))
    with pytest.raises(GeographicError, match="country_coordinates"):
        build_site(options(coordinates=(-74, 40.7)), STAMP)
    with pytest.raises(GeographicError, match="confirm_location"):
        build_site(options(confirmed=False), STAMP)


def test_osm_shared_node_clipping_and_stable_snapshot():
    site = build_site(options(), STAMP)
    plain = sample(site)
    network = network_for(site)
    second = segment_network(
        site, plain | {"elements": plain["elements"][::-1]}, "mirror", "another time", "other bytes"
    )
    assert network.skipped_ways == 1
    assert network.id == second.id
    assert [row.id for row in network.segments] == [row.id for row in second.segments]
    assert [row.osm_way_id for row in network.segments] == [5, 5, 6, 7]
    assert sum(row.length_m for row in network.segments if row.osm_way_id == 5) == pytest.approx(
        1000, abs=0.1
    )
    assert network.crossings[0].osm_tags["crossing"] == "unmarked"
    assert "sidewalk" not in network.segments[-1].osm_tags
    area, forward, _ = metric_buffer(site)
    for row in network.segments:
        assert area.buffer(0.02).covers(
            LineString([forward.transform(*point) for point in row.coordinates])
        )
    with pytest.raises(GeographicError, match="network_incomplete"):
        segment_network(site, plain | {"remark": "server timeout"}, "fixture", STAMP, "hash")


def test_provider_ambiguity_cache_offline_and_confirmation(tmp_path, monkeypatch):
    from hodos import geo_store

    monkeypatch.setenv("HODOS_GEOCODER_URL", "https://configured.example/search")
    store = GeographyStore(tmp_path)
    calls = []

    def fixture(url, args, timeout):
        calls.append(url)
        if "q" in args:
            candidates = [
                {
                    "lat": "35.19",
                    "lon": f"128.0{i}",
                    "display_name": f"School {i}",
                    "address": {"country_code": "kr"},
                }
                for i in [1, 2]
            ]
            return candidates, json.dumps(candidates).encode()
        raw = sample(store.sites()[0])
        return raw, json.dumps(raw).encode()

    monkeypatch.setattr(geo_store, "request_json", fixture)
    found = store.search("Fixture school", "KR")
    assert found["state"] == "ambiguous"
    assert len(store.sites()) == 0
    candidate = found["candidates"][1]
    assert store.search("fixture school", "KR")["cache"]
    with pytest.raises(GeographicError, match="candidate_mismatch"):
        store.new_site(options(method="geocoder", candidate_id=candidate["id"]))
    site = store.new_site(
        options(
            method="geocoder", candidate_id=candidate["id"], coordinates=candidate["coordinates"]
        )
    )
    network, status = store.acquire(site)
    assert status == "acquired"
    assert GeographyStore(tmp_path).acquire(site)[1] == "cached"
    assert len(calls) == 2

    def offline(*_):
        raise OSError("fixture")

    monkeypatch.setattr(geo_store, "request_json", offline)
    monkeypatch.setattr(geo_store, "sleep", lambda _: None)
    assert store.acquire(site, refresh=True)[1] == "offline_fallback"
    assert store.state(site)["network"]["id"] == network.id
    assert store.state(site)["area"]["features"][0]["geometry"]["type"] == "Point"
    assert all(row.srri is None for row in store.state(site)["segments"])
    refusals = []

    def throttled(url, *_):
        headers = Message()
        headers["Retry-After"] = "120"
        refusals.append(url)
        raise HTTPError(url, 429, "fixture", headers, None)

    monkeypatch.setattr(geo_store, "request_json", throttled)
    assert store.acquire(site, refresh=True)[1] == "offline_fallback"
    assert store.acquire(site, refresh=True)[1] == "offline_fallback"
    assert refusals == [store.overpass]


def test_photon_and_portable_map_context(tmp_path, monkeypatch):
    from hodos import geo_store

    monkeypatch.delenv("HODOS_GEOCODER_URL", raising=False)
    monkeypatch.delenv("HODOS_GEOCODER_KIND", raising=False)
    store = GeographyStore(tmp_path)
    site = store.new_site(options())
    received = []

    def fetch(endpoint, args, _timeout):
        received.append((endpoint, args))
        if endpoint == geo_store.PHOTON:
            payload = {
                "type": "FeatureCollection",
                "features": [
                    {
                        "geometry": {"type": "Point", "coordinates": [128.08, 35.19]},
                        "properties": {
                            "name": "School",
                            "street": "Street",
                            "housenumber": "15",
                            "city": "Jinju",
                            "countrycode": "KR",
                            "osm_type": "W",
                            "osm_id": 42,
                        },
                    }
                ],
            }
        else:
            payload = sample(site)
        return payload, json.dumps(payload).encode()

    monkeypatch.setattr(geo_store, "request_json", fetch)
    result = store.search("School", "KR")
    (candidate,) = result["candidates"]
    assert candidate["coordinates"] == [128.08, 35.19]
    assert candidate["label"] == "School, 15 Street, Jinju" and candidate["osm_ref"] == "W/42"
    assert received[0][1] == {"q": "School", "limit": 6, "countrycode": "KR"}
    context, outcome = store.acquire_context(site)
    assert context.features and outcome == "acquired"
    assert store.network(site) is None
    assert GeographyStore(tmp_path).acquire_context(site) == (context, "cached")
    assert len(received) == 2 and store.state(site)["context"]["raw_sha256"] == context.raw_sha256
    monkeypatch.setenv("HODOS_GEOCODER_KIND", "offline")
    with pytest.raises(GeographicError, match="geocoder_unconfigured"):
        GeographyStore(tmp_path).search("School", "KR")


def test_associations_and_exif_are_explicit():
    site = build_site(options(), STAMP)
    net = network_for(site)
    segment = net.segments[0]
    params = {"analysis_id": KEY, "snapshot_id": net.id, "reference": "fixture"}
    unknown = AssociationInput.model_validate(params)
    assert check_association(unknown, site, net, None) is None
    with pytest.raises(GeographicError, match="unknown_location_fields"):
        check_association(unknown.model_copy(update={"segment_ids": [segment.id]}), site, net, None)
    selected = unknown.model_copy(
        update={
            "method": "manual",
            "point": site.coordinates,
            "confirmed": True,
            "segment_ids": [segment.id],
        }
    )
    assert check_association(selected, site, net, None) == site.coordinates
    with pytest.raises(GeographicError, match="observation_outside"):
        check_association(selected.model_copy(update={"point": (129, 35)}), site, net, None)
    gps = Image.Exif()
    rational = TiffImagePlugin.IFDRational
    gps[34853] = {
        1: "N",
        2: (rational(35), rational(12), rational(0)),
        3: "W",
        4: (rational(128), rational(6), rational(0)),
    }
    out = io.BytesIO()
    Image.new("RGB", (4, 4)).save(out, "JPEG", exif=gps)
    assert photo_location(out.getvalue()) == pytest.approx((-128.1, 35.2))
    assert photo_location(b"not an image") is None


def recorded(segment, index, at=None, **changes):
    analytics = example(motor=15 if index == 1 else 30)
    analytics.source_analysis_id = f"synthetic-{index}"
    result = assess(analytics, complete())
    return Observation.model_validate(
        {
            "id": f"fixture-{index}",
            "site_id": segment.site_id,
            "snapshot_id": segment.snapshot_id,
            "segment_ids": [segment.id],
            "method": "manual",
            "point": segment.coordinates[0],
            "reference": "synthetic-only fixture",
            "confirmed": True,
            "location_quality": "reviewed",
            "context": "stationary comparable fixture",
            "captured_at": at or datetime(2026, 12, 3, 12, index, tzinfo=UTC),
            "recorded_at": STAMP,
            "source_sha256": str(index) * 64,
            "media_seconds": 30,
            "class_scope": [],
            "sample_hz": 5,
            "assessment": result,
        }
        | changes
    )


def test_segment_aggregation_no_extrapolation_deduplication_and_comparison():
    site = build_site(options(), STAMP)
    segment, other, *_ = network_for(site).segments
    one = recorded(segment, 1)
    two = recorded(segment, 2)
    duplicates = two.model_copy(update={"id": "duplicated", "source_sha256": one.source_sha256})
    merged = aggregate(segment, [one, two])
    assert merged.state == "complete" and merged.srri is None
    assert merged.srri_bounds == pytest.approx((50, 57.5))
    assert merged.eligible_seconds == 60
    assert merged.pooled["motor_flow"].value == 22.5
    assert len(aggregate(segment, [one, duplicates]).excluded_observations) == 1
    assert one.captured_at is not None
    overlap = two.model_copy(update={"captured_at": one.captured_at + timedelta(seconds=2)})
    assert aggregate(segment, [one, overlap]).state == "incomparable"
    assert (
        aggregate(segment, [one, two.model_copy(update={"context": "another protocol"})]).state
        == "incomparable"
    )
    illustrative = one.model_copy(
        update={"method": "illustrative", "confirmed": False, "location_quality": "illustrative"}
    )
    assert aggregate(segment, [illustrative]).state == "unobserved"
    target = recorded(other, 3)
    assert compare(aggregate(segment, [one]), aggregate(other, [target])).outcome == "right_higher"
    same_media = target.model_copy(update={"source_sha256": one.source_sha256})
    assert (
        compare(aggregate(segment, [one]), aggregate(other, [same_media])).outcome == "incomparable"
    )
    partial_score = target.assessment.srri.model_copy(
        update={"state": "partial", "value": None, "lower": 20, "upper": 80},
    )
    partial = target.model_copy(
        update={"assessment": target.assessment.model_copy(update={"srri": partial_score})},
    )
    assert compare(aggregate(segment, [one]), aggregate(other, [partial])).outcome == "overlapping"
