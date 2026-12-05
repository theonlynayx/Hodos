"""Portable OpenStreetMap context kept separate from scientific road snapshots."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from hodos.geography import (
    CREDIT,
    OSM_LICENSE,
    Coordinate,
    GeographicError,
    Site,
    collection,
    feature,
)

CONTEXT_RECORD = "map-context-v1"
MAX_FEATURES = 3500


class ContextShape(BaseModel):
    model_config = ConfigDict(extra="forbid")
    osm_way_id: int = Field(gt=0)
    kind: Literal["context_road", "context_building", "context_water", "context_green"]
    area: bool
    coordinates: list[Coordinate] = Field(min_length=2, max_length=3000)
    name: str = Field(max_length=140)


class MapContext(BaseModel):
    model_config = ConfigDict(extra="forbid")
    site_id: str
    acquired_at: str
    source: str
    raw_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    skipped_ways: int = Field(default=0, ge=0)
    features: list[ContextShape] = Field(max_length=MAX_FEATURES)

    def geojson(self):
        return collection(
            [
                feature(
                    "Polygon" if row.area else "LineString",
                    [row.coordinates] if row.area else row.coordinates,
                    {"kind": row.kind, "name": row.name, "osm_way_id": row.osm_way_id},
                    f"context-{row.osm_way_id}",
                )
                for row in self.features
            ],
            source=self.source,
            acquired_at=self.acquired_at,
            attribution=CREDIT,
            license=OSM_LICENSE,
            raw_sha256=self.raw_sha256,
            skipped_ways=self.skipped_ways,
        )


def context_query(site: Site) -> str:
    west, south, east, north = site.bbox
    x_pad, y_pad = (east - west) / 4, (north - south) / 4
    bbox = ",".join(
        f"{value:.7f}"
        for value in (
            max(-90, south - y_pad),
            max(-180, west - x_pad),
            min(90, north + y_pad),
            min(180, east + x_pad),
        )
    )
    return (
        "[out:json][timeout:18][maxsize:16777216];("
        f'way["highway"]({bbox});way["building"]({bbox});'
        f'way["waterway"]({bbox});way["natural"="water"]({bbox});'
        f'way["leisure"~"^(park|garden|pitch)$"]({bbox});'
        f'way["landuse"="grass"]({bbox}););out geom;'
    )


def build_context(site: Site, raw: object, source: str, when: str, checksum: str) -> MapContext:
    if not isinstance(raw, dict) or raw.get("remark") or not isinstance(raw.get("elements"), list):
        raise GeographicError("network_incomplete")
    features: list[ContextShape] = []
    skipped = 0
    for row in raw["elements"]:
        if row.get("type") != "way":
            continue
        try:
            tags = row.get("tags", {})
            positions = [(point["lon"], point["lat"]) for point in row["geometry"]]
            closed = len(positions) >= 4 and positions[0] == positions[-1]
            kind = (
                "context_road"
                if "highway" in tags
                else "context_building"
                if "building" in tags
                else "context_water"
                if "waterway" in tags or tags.get("natural") == "water"
                else "context_green"
            )
            features.append(
                ContextShape(
                    osm_way_id=row["id"],
                    kind=kind,
                    area=closed and kind != "context_road",
                    coordinates=positions,
                    name=tags.get("name", "")[:140],
                )
            )
        except (ValueError, KeyError, TypeError, AttributeError):
            skipped += 1
        if len(features) > MAX_FEATURES:
            raise GeographicError("provider_size")
    if skipped and not features:
        raise GeographicError("network_incomplete")
    return MapContext(
        site_id=site.id,
        source=source,
        acquired_at=when,
        raw_sha256=checksum,
        features=features,
        skipped_ways=skipped,
    )
