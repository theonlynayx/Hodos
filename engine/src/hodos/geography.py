"""Versioned study geography and deterministic OSM way segmentation."""

import hashlib
import json
from collections import Counter
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter
from pyproj import CRS, Transformer
from shapely.geometry import GeometryCollection, LineString, MultiLineString, Point, Polygon
from shapely.geometry.base import BaseGeometry
from shapely.geometry.polygon import orient

METHOD = "hodos-geography-v1"
SEGMENTATION = "osm-shared-nodes-and-buffer-v1"
CREDIT = "© OpenStreetMap contributors"
OSM_LICENSE = "https://opendatacommons.org/licenses/odbl/1-0/"
WGS84 = "OGC:CRS84"
TAG_KEYS = frozenset(
    {
        "highway",
        "footway",
        "cycleway",
        "kerb",
        "segregated",
        "tactile_paving",
        "name",
        "name:ko",
        "oneway",
        "sidewalk",
        "sidewalk:left",
        "sidewalk:right",
        "sidewalk:both",
        "crossing",
        "crossing:markings",
        "foot",
        "bicycle",
        "access",
        "vehicle",
        "motor_vehicle",
        "maxspeed",
        "lanes",
        "surface",
        "lit",
        "bridge",
        "tunnel",
        "layer",
    }
)
type Lon = Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)]
type Lat = Annotated[float, Field(ge=-90, le=90, allow_inf_nan=False)]
type Coordinate = tuple[Lon, Lat]
type XY = tuple[float, float]
POSITION: TypeAdapter[Coordinate] = TypeAdapter(Coordinate)
type Method = Literal["manual", "map", "geocoder"]
type UserText = Annotated[str, Field(min_length=1, max_length=500, pattern=r"\S")]


def fingerprint(value) -> str:
    payload = json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )
    return hashlib.sha256(payload.encode()).hexdigest()


class GeographicError(ValueError):
    """Stable user-facing geographic diagnostic."""


class Candidate(BaseModel):
    id: str
    label: str
    coordinates: Coordinate
    country: str
    source: str
    osm_ref: str | None = None
    queried_at: str


class SiteInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: UserText
    country: Annotated[str, Field(pattern=r"^[A-Z]{2}$")] | None = None
    coordinates: Coordinate
    radius_m: Annotated[float, Field(ge=50, le=2000, allow_inf_nan=False)] = 500
    method: Method = "manual"
    source: UserText
    candidate_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    confirmed: bool
    geographic_demo: bool = False


class Site(BaseModel):
    schema_version: Literal[1] = 1
    methodology: str = METHOD
    id: str
    label: str
    country: str | None
    coordinates: Coordinate
    radius_m: float
    method: Method
    source: str
    candidate: Candidate | None = None
    geographic_demo: bool
    confirmed_at: str
    interchange_crs: str = WGS84
    metric_crs: str
    area_m2: float
    boundary: list[Coordinate]
    bbox: tuple[float, float, float, float]


class Segment(BaseModel):
    id: str
    snapshot_id: str
    site_id: str
    osm_way_id: int
    osm_version: int | None
    coordinates: list[Coordinate] = Field(min_length=2)
    length_m: float = Field(gt=0, allow_inf_nan=False)
    osm_tags: dict[str, str]


class Crossing(BaseModel):
    osm_node_id: int
    osm_version: int | None
    coordinates: Coordinate
    osm_tags: dict[str, str]


class Network(BaseModel):
    schema_version: Literal[1] = 1
    segmentation: str = SEGMENTATION
    id: str
    site_id: str
    metric_crs: str
    source: str
    acquired_at: str
    osm_timestamp: str | None
    request: str
    raw_sha256: str
    attribution: str = CREDIT
    license: str = OSM_LICENSE
    ways_seen: int
    skipped_ways: int
    segments: list[Segment]
    crossings: list[Crossing] = Field(default_factory=list)


def round_point(x: float, y: float) -> Coordinate:
    return POSITION.validate_python((round(x, 7), round(y, 7)))


def projected_crs(center: Coordinate, country: str | None) -> str:
    lon, lat = center
    if abs(lat) > 85:
        raise GeographicError("map_extent")
    if country == "KR":
        area = CRS.from_epsg(5179).area_of_use
        if area and area.west <= lon <= area.east and area.south <= lat <= area.north:
            return "EPSG:5179"
        raise GeographicError("country_coordinates")
    return f"+proj=aeqd +lat_0={lat} +lon_0={lon} +datum=WGS84 +units=m +type=crs"


def transformers(metric_crs: str) -> tuple[Transformer, Transformer]:
    return (
        Transformer.from_crs(WGS84, metric_crs, always_xy=True),
        Transformer.from_crs(metric_crs, WGS84, always_xy=True),
    )


def metric_buffer(site: Site) -> tuple[Polygon, Transformer, Transformer]:
    forward, reverse = transformers(site.metric_crs)
    x, y = forward.transform(*site.coordinates, errcheck=True)
    polygon = Point(x, y).buffer(site.radius_m, quad_segs=64)
    return polygon, forward, reverse


def build_site(options: SiteInput, confirmed_at: str, candidate: Candidate | None = None) -> Site:
    if not options.confirmed:
        raise GeographicError("confirm_location")
    if options.method == "geocoder" and (
        candidate is None
        or candidate.id != options.candidate_id
        or candidate.coordinates != options.coordinates
        or candidate.country != (options.country or "")
    ):
        raise GeographicError("candidate_mismatch")
    if options.method != "geocoder" and options.candidate_id is not None:
        raise GeographicError("candidate_mismatch")
    metric_crs = projected_crs(options.coordinates, options.country)
    site_id = fingerprint(
        {
            "methodology": METHOD,
            "label": options.label,
            "point": options.coordinates,
            "radius": options.radius_m,
            "demo": options.geographic_demo,
            "crs": metric_crs,
        }
    )[:32]
    provisional = Site(
        id=site_id,
        label=options.label,
        country=options.country,
        coordinates=options.coordinates,
        radius_m=options.radius_m,
        method=options.method,
        source=options.source,
        candidate=candidate,
        geographic_demo=options.geographic_demo,
        confirmed_at=confirmed_at,
        metric_crs=metric_crs,
        area_m2=0,
        boundary=[],
        bbox=(0, 0, 0, 0),
    )
    polygon, _, back = metric_buffer(provisional)
    ring = [
        round_point(*back.transform(x, y, errcheck=True))
        for x, y in orient(polygon, sign=1).exterior.coords
    ]
    boundary = Polygon(ring)
    if not boundary.is_valid or boundary.bounds[2] - boundary.bounds[0] > 180:
        raise GeographicError("map_extent")
    return provisional.model_copy(
        update={"boundary": ring, "area_m2": polygon.area, "bbox": boundary.bounds}
    )


def road_query(site: Site) -> str:
    west, south, east, north = site.bbox
    margin = 0.00005
    bbox = f"{south - margin:.7f},{west - margin:.7f},{north + margin:.7f},{east + margin:.7f}"
    return (
        f"[out:json][timeout:18][maxsize:16777216];"
        f'(way["highway"]({bbox});node["highway"="crossing"]({bbox}););out meta geom;'
    )


def line_parts(geometry: BaseGeometry):
    if isinstance(geometry, LineString):
        if not geometry.is_empty:
            yield geometry
    elif isinstance(geometry, GeometryCollection | MultiLineString):
        for part in geometry.geoms:
            yield from line_parts(part)


def checked_ways(payload: dict):
    ways = {}
    seen = 0
    for row in payload["elements"]:
        if not isinstance(row, dict) or row.get("type") != "way":
            continue
        seen += 1
        try:
            geometry = row["geometry"]
            positions = [
                POSITION.validate_python((point["lon"], point["lat"])) for point in geometry
            ]
            nodes = tuple(row["nodes"])
            key = row["id"]
            tags = row["tags"]
            if (
                not isinstance(key, int)
                or key < 1
                or len(nodes) != len(positions)
                or len(positions) < 2
            ):
                continue
            if any(not isinstance(node, int) for node in nodes) or not isinstance(
                tags.get("highway"), str
            ):
                continue
            attributes = {
                key: value
                for key, value in sorted(tags.items())
                if key in TAG_KEYS and isinstance(value, str)
            }
            version = row.get("version")
            ways[key] = (
                nodes,
                positions,
                attributes,
                version if isinstance(version, int) else None,
            )
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
    return ways, seen


def segment_network(
    site: Site, payload: dict, source: str, acquired_at: str, raw_sha256: str
) -> Network:
    if payload.get("remark") or not isinstance(payload.get("elements"), list):
        raise GeographicError("network_incomplete")
    ways, seen = checked_ways(payload)
    if seen and not ways:
        raise GeographicError("network_incomplete")
    shared = Counter(node for nodes, _, _, _ in ways.values() for node in set(nodes))
    polygon, forward, reverse = metric_buffer(site)
    crossings = []
    for row in payload["elements"]:
        if not isinstance(row, dict) or row.get("type") != "node":
            continue
        try:
            tags = row["tags"]
            point = POSITION.validate_python((row["lon"], row["lat"]))
            if tags.get("highway") == "crossing" and polygon.covers(
                Point(*forward.transform(*point))
            ):
                crossings.append(
                    Crossing(
                        osm_node_id=row["id"],
                        osm_version=row.get("version"),
                        coordinates=point,
                        osm_tags={
                            k: v for k, v in tags.items() if k in TAG_KEYS and isinstance(v, str)
                        },
                    )
                )
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
    crossings.sort(key=lambda row: row.osm_node_id)
    # Normalize order and preserve stable geometry identity across unchanged downloads.
    snapshot = fingerprint(
        [site.id, SEGMENTATION, sorted(ways.items()), [row.model_dump() for row in crossings]]
    )[:32]
    segments_by_id = {}
    for way, (nodes, coordinates, tags, version) in sorted(ways.items()):
        xs, ys = forward.transform(
            [p[0] for p in coordinates], [p[1] for p in coordinates], errcheck=True
        )
        road = list(zip(xs, ys, strict=True))
        cuts = [0, *(i for i in range(1, len(nodes) - 1) if shared[nodes[i]] > 1), len(nodes) - 1]
        for left, right in zip(cuts, cuts[1:], strict=False):
            geometry = LineString(road[left : right + 1])
            if not geometry.is_valid:
                continue
            for part in line_parts(geometry.intersection(polygon)):
                if part.length < 0.05:
                    continue
                points = [
                    round_point(*reverse.transform(x, y, errcheck=True)) for x, y in part.coords
                ]
                if len(set(points)) < 2:
                    continue
                segment_id = fingerprint([snapshot, way, min(points, points[::-1])])[:32]
                segments_by_id[segment_id] = Segment(
                    id=segment_id,
                    snapshot_id=snapshot,
                    site_id=site.id,
                    osm_way_id=way,
                    osm_version=version,
                    coordinates=points,
                    length_m=part.length,
                    osm_tags=tags,
                )
    osm = payload.get("osm3s")
    return Network(
        id=snapshot,
        site_id=site.id,
        metric_crs=site.metric_crs,
        source=source,
        acquired_at=acquired_at,
        osm_timestamp=osm.get("timestamp_osm_base") if isinstance(osm, dict) else None,
        request=road_query(site),
        raw_sha256=raw_sha256,
        ways_seen=seen,
        skipped_ways=seen - len(ways),
        segments=sorted(segments_by_id.values(), key=lambda row: (row.osm_way_id, row.id)),
        crossings=crossings,
    )


def feature(kind: str, coordinates, properties: dict, key: str | None = None) -> dict:
    item = {
        "type": "Feature",
        "geometry": {"type": kind, "coordinates": coordinates},
        "properties": properties,
    }
    return item | {"id": key} if key else item


def collection(features: list[dict], **provenance) -> dict:
    return {"type": "FeatureCollection", "features": features, **provenance}
