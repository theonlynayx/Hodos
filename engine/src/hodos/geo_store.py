"""Local geographic records and capped, explicitly triggered provider requests."""

import hashlib
import io
import json
import os
import sqlite3
from contextlib import closing
from email.utils import parsedate_to_datetime
from math import isfinite
from pathlib import Path
from threading import Lock
from time import monotonic, sleep, time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel

from hodos import __version__
from hodos.geo_assessment import Observation, aggregate
from hodos.geography import (
    CREDIT,
    METHOD,
    OSM_LICENSE,
    POSITION,
    Candidate,
    Coordinate,
    GeographicError,
    Network,
    Site,
    SiteInput,
    build_site,
    collection,
    feature,
    fingerprint,
    road_query,
    segment_network,
)
from hodos.map_context import CONTEXT_RECORD, MapContext, build_context, context_query
from hodos.project_schema import ProjectKind
from hodos.research import now, storage_guard, write_json

OVERPASS = "https://maps.vk.com/osm/tools/overpass/api/interpreter"
USER_AGENT = f"Hodos/{__version__} (+https://github.com/theonlynayx/Hodos)"
MAX_RESPONSE = 8 * 1024**2
PHOTON = "https://photon.komoot.io/api/"
PHOTON_POLICY = "https://github.com/komoot/photon#using-the-api"
GEOCODER_LOCK = Lock()
GEOCODER_NEXT: dict[str, float] = {}


def request_json(endpoint: str, values: dict, timeout: int) -> tuple[object, bytes]:
    if urlsplit(endpoint).scheme != "https":
        raise GeographicError("provider_configuration")
    request = Request(
        endpoint + ("&" if "?" in endpoint else "?") + urlencode(values),
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        },
    )
    with urlopen(request, timeout=timeout) as response:
        payload = response.read(MAX_RESPONSE + 1)
    if len(payload) > MAX_RESPONSE:
        raise GeographicError("provider_size")
    return json.loads(payload), payload


def parse_candidates(raw, endpoint: str, acquired: str) -> list[Candidate]:
    if isinstance(raw, dict) and raw.get("type") == "FeatureCollection":
        features = raw.get("features")
        if not isinstance(features, list):
            raise GeographicError("geocoder_response")
        raw = []
        for item in features[:8]:
            try:
                geometry = item["geometry"]
                if geometry["type"] != "Point":
                    continue
                lon, lat = geometry["coordinates"]
                props = item["properties"]
                street = " ".join(
                    str(props[key]) for key in ("housenumber", "street") if props.get(key)
                )
                parts = [props.get("name"), street]
                parts += [props.get(key) for key in ("district", "city", "state", "country")]
                label = ", ".join(
                    dict.fromkeys(part for part in parts if isinstance(part, str) and part)
                )
                if not label:
                    continue
                candidate = {
                    "lon": lon,
                    "lat": lat,
                    "display_name": label,
                    "address": {"country_code": props.get("countrycode") or ""},
                }
                if props.get("osm_type") and props.get("osm_id"):
                    candidate.update(osm_type=props["osm_type"], osm_id=props["osm_id"])
                raw.append(candidate)
            except (ValueError, KeyError, AttributeError, TypeError):
                continue
    if not isinstance(raw, list):
        raise GeographicError("geocoder_response")
    result = {}
    for value in raw[:8]:
        try:
            point = POSITION.validate_python((value["lon"], value["lat"]))
            label = str(value["display_name"])[:500]
            address = value.get("address", {})
            country = (
                str(address.get("country_code", "")).upper() if isinstance(address, dict) else ""
            )
            osm = (
                f"{value['osm_type']}/{value['osm_id']}"
                if "osm_type" in value and "osm_id" in value
                else None
            )
            key = fingerprint([endpoint, point, osm, label])
            result[key] = Candidate(
                id=key,
                label=label,
                coordinates=point,
                country=country,
                source=endpoint,
                osm_ref=osm,
                queried_at=acquired,
            )
        except (ValueError, KeyError, TypeError):
            continue
    return list(result.values())


def photo_location(source: bytes | Path) -> Coordinate | None:
    try:
        with Image.open(io.BytesIO(source) if isinstance(source, bytes) else source) as image:
            gps = image.getexif().get_ifd(34853)
        lat_ref, lon_ref = gps[1], gps[3]
        if lat_ref not in {"N", "S"} or lon_ref not in {"E", "W"}:
            return None

        def angle(values, reference):
            degree, minute, second = map(float, values)
            if (
                not all(isfinite(x) and x >= 0 for x in (degree, minute, second))
                or minute >= 60
                or second >= 60
            ):
                raise ValueError("Invalid GPS components")
            result = degree + minute / 60 + second / 3600
            return -result if reference in {"S", "W"} else result

        return POSITION.validate_python((angle(gps[4], lon_ref), angle(gps[2], lat_ref)))
    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        TypeError,
        KeyError,
        ZeroDivisionError,
        Image.DecompressionBombError,
    ):
        return None


class GeographyStore:
    def __init__(
        self, root: Path, database_path: Path | None = None, *, kind: ProjectKind = "research"
    ):
        self.root = root
        self.base = root / "artifacts/geography"
        self.path = database_path or self.base / "geography.sqlite"
        self.kind = kind
        self.base.mkdir(parents=True, exist_ok=True)
        self.provider_lock = Lock()
        self.provider_not_before: dict[str, float] = {}
        self.overpass = os.environ.get("HODOS_OVERPASS_URL", OVERPASS)
        self.geocoder = os.environ.get("HODOS_GEOCODER_URL", PHOTON)
        self.geocoder_kind = os.environ.get(
            "HODOS_GEOCODER_KIND", "photon" if self.geocoder == PHOTON else "nominatim"
        )
        if self.geocoder_kind == "offline":
            self.geocoder = ""
        self.geocoder_policy = PHOTON_POLICY if self.geocoder == PHOTON else None
        self.provider_preferences = self.base / "provider-preferences.json"
        with closing(self.connect()) as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS records("
                "kind TEXT, id TEXT, parent TEXT, payload TEXT NOT NULL, PRIMARY KEY(kind,id))"
            )

    def connect(self):
        db = sqlite3.connect(self.path, timeout=8)
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        return db

    def put(self, kind: str, key: str, parent: str, value):
        payload = (
            value.model_dump_json()
            if isinstance(value, BaseModel)
            else json.dumps(value, ensure_ascii=False, allow_nan=False)
        )
        with closing(self.connect()) as db, db:
            db.execute(
                "INSERT OR IGNORE INTO records VALUES (?,?,?,?)", (kind, key, parent, payload)
            )

    def get(self, kind: str, key: str) -> str:
        with closing(self.connect()) as db:
            row = db.execute(
                "SELECT payload FROM records WHERE kind=? AND id=?", (kind, key)
            ).fetchone()
        if row is None:
            raise KeyError(key)
        return row[0]

    def rows(self, kind: str, parent: str | None = None) -> list[str]:
        with closing(self.connect()) as db:
            if parent is None:
                rows = db.execute(
                    "SELECT payload FROM records WHERE kind=? ORDER BY rowid DESC", (kind,)
                ).fetchall()
            else:
                rows = db.execute(
                    "SELECT payload FROM records WHERE kind=? AND parent=? ORDER BY rowid DESC",
                    (kind, parent),
                ).fetchall()
        return [row[0] for row in rows]

    def site(self, key: str) -> Site:
        return Site.model_validate_json(self.get("site", key))

    def sites(self) -> list[Site]:
        return [Site.model_validate_json(payload) for payload in self.rows("site")]

    def new_site(self, options: SiteInput) -> Site:
        candidate = None
        if options.candidate_id:
            candidate = Candidate.model_validate_json(self.get("candidate", options.candidate_id))
        site = build_site(options, now(), candidate)
        self.put("site", site.id, "", site)
        return self.site(site.id)

    def search(self, query: str, country: str | None) -> dict:
        normalized = " ".join(query.split())
        identity = [self.geocoder, normalized.casefold(), country or ""]
        if self.geocoder_kind == "photon":
            identity.append("photon")
        key = fingerprint(identity)
        with GEOCODER_LOCK:
            if not self.provider_state()["geocoder_enabled"]:
                raise GeographicError("geocoder_unconfigured")
            if self.geocoder_kind not in {"photon", "nominatim"}:
                raise GeographicError("provider_configuration")
            try:
                return json.loads(self.get("search", key)) | {
                    "cache": True,
                    "policy": self.geocoder_policy,
                }
            except KeyError:
                pass
            remaining = GEOCODER_NEXT.get(self.geocoder, 0) - monotonic()
            if remaining > 1.1:
                raise GeographicError("geocoder_unavailable")
            if remaining > 0:
                sleep(remaining)
            GEOCODER_NEXT[self.geocoder] = monotonic() + 1.1
            args = {"q": normalized, "limit": 6}
            if self.geocoder_kind == "nominatim":
                args.update(format="jsonv2", addressdetails=1)
            if country:
                if self.geocoder_kind == "photon":
                    args["countrycode"] = country.upper()
                else:
                    args["countrycodes"] = country.lower()
            try:
                raw, _ = request_json(self.geocoder, args, 12)
                acquired_at = now()
                candidates = parse_candidates(raw, self.geocoder, acquired_at)
            except HTTPError as exc:
                self.defer_provider(self.geocoder, exc)
                GEOCODER_NEXT[self.geocoder] = max(
                    GEOCODER_NEXT[self.geocoder], self.provider_not_before.get(self.geocoder, 0)
                )
                raise GeographicError("geocoder_unavailable") from exc
            except (URLError, OSError, ValueError) as exc:
                raise GeographicError("geocoder_unavailable") from exc
            for candidate in candidates:
                self.put("candidate", candidate.id, key, candidate)
            state = "ambiguous" if len(candidates) > 1 else "single" if candidates else "empty"
            result = {
                "state": state,
                "candidates": [item.model_dump(mode="json") for item in candidates],
                "policy": self.geocoder_policy,
                "provider": self.geocoder,
            }
            self.put("search", key, "", result)
            return result | {"cache": False}

    def provider_state(self) -> dict:
        try:
            value = json.loads(self.provider_preferences.read_text(encoding="utf-8"))
            preference = value.get("online_search") is True
        except FileNotFoundError:
            preference = True
        except (OSError, ValueError, AttributeError):
            preference = False
        return {
            "geocoder_enabled": bool(self.geocoder and preference),
            "geocoder_configured": bool(self.geocoder),
            "geocoder_kind": self.geocoder_kind,
            "geocoder_policy": self.geocoder_policy,
        }

    def set_online_search(self, enabled: bool) -> dict:
        with GEOCODER_LOCK:
            write_json(self.provider_preferences, {"online_search": enabled})
            return self.provider_state()

    def networks(self, site: Site) -> list[Network]:
        return [Network.model_validate_json(payload) for payload in self.rows("network", site.id)]

    def network(self, site: Site, selection: str | None = None) -> Network | None:
        if selection:
            result = Network.model_validate_json(self.get("network", selection))
            if result.site_id != site.id:
                raise GeographicError("network_mismatch")
            return result
        try:
            current = json.loads(self.get("network-current", site.id))
            return Network.model_validate_json(self.get("network", current))
        except KeyError:
            return None

    def defer_provider(self, endpoint: str, error: HTTPError) -> bool:
        retry = error.headers.get("Retry-After") if error.headers else None
        if retry is None and error.code != 429:
            return False
        try:
            delay = (
                int(retry)
                if retry and retry.isdigit()
                else (parsedate_to_datetime(retry).timestamp() - time() if retry else 60)
            )
        except (ValueError, TypeError, OverflowError):
            delay = 60
        self.provider_not_before[endpoint] = monotonic() + max(1.1, delay)
        return True

    def acquire(self, site: Site, refresh: bool = False) -> tuple[Network, str]:
        with self.provider_lock:
            cached = self.network(site)
            if cached and not refresh:
                return cached, "cached"
            if monotonic() < self.provider_not_before.get(self.overpass, 0):
                if cached:
                    return cached, "offline_fallback"
                raise GeographicError("network_unavailable")
            storage_guard(self.root, 32 * 1024**2)
            query = road_query(site)
            for attempt in range(2):
                try:
                    raw, data = request_json(self.overpass, {"data": query}, 27)
                    if not isinstance(raw, dict):
                        raise GeographicError("network_incomplete")
                    digest = hashlib.sha256(data).hexdigest()
                    network = segment_network(site, raw, self.overpass, now(), digest)
                    self.put("network-raw", digest, site.id, data.decode("utf-8"))
                    self.put("network", network.id, site.id, network)
                    with closing(self.connect()) as db, db:
                        db.execute(
                            "INSERT OR REPLACE INTO records VALUES (?,?,?,?)",
                            ("network-current", site.id, "", json.dumps(network.id)),
                        )
                    return Network.model_validate_json(
                        self.get("network", network.id)
                    ), "unchanged" if cached and cached.id == network.id else "acquired"
                except HTTPError as exc:
                    if self.defer_provider(self.overpass, exc) or exc.code not in {
                        500,
                        502,
                        503,
                        504,
                    }:
                        break
                except (URLError, OSError):
                    pass
                except ValueError:
                    break
                if attempt == 0:
                    sleep(1.2)
            if cached:
                return cached, "offline_fallback"
            raise GeographicError("network_unavailable")

    def observations(self, site: Site) -> list[Observation]:
        return [
            Observation.model_validate_json(payload)
            for payload in self.rows("observation", site.id)
        ]

    def map_context(self, site: Site) -> MapContext | None:
        try:
            return MapContext.model_validate_json(self.get(CONTEXT_RECORD, site.id))
        except KeyError:
            return None

    def acquire_context(self, site: Site) -> tuple[MapContext, str]:
        with self.provider_lock:
            cached = self.map_context(site)
            if cached is not None:
                return cached, "cached"
            if monotonic() < self.provider_not_before.get(self.overpass, 0):
                raise GeographicError("network_unavailable")
            storage_guard(self.root, 32 * 1024**2)
            try:
                raw, data = request_json(self.overpass, {"data": context_query(site)}, 27)
                context = build_context(
                    site, raw, self.overpass, now(), hashlib.sha256(data).hexdigest()
                )
            except HTTPError as exc:
                self.defer_provider(self.overpass, exc)
                raise GeographicError("network_unavailable") from exc
            except GeographicError:
                raise
            except (URLError, OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
                raise GeographicError("network_unavailable") from exc
            with closing(self.connect()) as db, db:
                db.executemany(
                    "INSERT OR IGNORE INTO records VALUES (?,?,?,?)",
                    [
                        (CONTEXT_RECORD, site.id, site.id, context.model_dump_json()),
                        (
                            "context-raw",
                            context.raw_sha256,
                            site.id,
                            json.dumps(data.decode("utf-8")),
                        ),
                    ],
                )
            return self.map_context(site) or context, "acquired"

    def register_photo(self, image: bytes):
        digest = hashlib.sha256(image).hexdigest()
        return self.record_photo_location(digest, photo_location(image))

    def record_photo_location(self, digest: str, point: Coordinate | None):
        if point is not None:
            self.put("image-gps", digest, "", {"point": point, "inspected_at": now()})
        return {"sha256": digest, "point": point, "state": "metadata" if point else "unknown"}

    def gps(self, digest: str) -> Coordinate | None:
        try:
            return POSITION.validate_python(json.loads(self.get("image-gps", digest))["point"])
        except KeyError:
            return None

    def state(self, site: Site, selection: str | None = None) -> dict:
        network = self.network(site, selection)
        context = self.map_context(site)
        observations = self.observations(site)
        segments = network.segments if network else []
        by_segment = {}
        for observation in observations:
            for segment_id in observation.segment_ids:
                by_segment.setdefault(segment_id, []).append(observation)
        results = [
            aggregate(segment, by_segment.get(segment.id, []), simulated=self.kind == "simulation")
            for segment in segments
        ]
        base = [
            feature(
                "Point",
                site.coordinates,
                {"kind": "school", "name": site.label, "source": site.source},
                site.id,
            ),
            feature(
                "Polygon",
                [site.boundary],
                {
                    "kind": "study_area",
                    "radius_m": site.radius_m,
                    "area_m2": site.area_m2,
                    "metric_crs": site.metric_crs,
                },
            ),
        ]
        roads = [
            feature(
                "LineString",
                segment.coordinates,
                {
                    "kind": "road",
                    "segment_id": segment.id,
                    "snapshot_id": segment.snapshot_id,
                    "osm_way_id": segment.osm_way_id,
                    "osm_version": segment.osm_version,
                    "osm_tags": segment.osm_tags,
                    "length_m": segment.length_m,
                },
                segment.id,
            )
            for segment in segments
        ]
        assessments = [
            row
            | {
                "properties": row["properties"]
                | {
                    "state": result.state,
                    "assessment": result.model_dump(mode="json"),
                    "srri": result.srri,
                    "dqi": result.dqi,
                    "completeness": result.completeness,
                    "coverage": result.coverage,
                    "osm_sidewalk_reported": any(
                        key.startswith("sidewalk") for key in row["properties"]["osm_tags"]
                    ),
                }
            }
            for row, result in zip(roads, results, strict=True)
        ]
        crossings = [
            feature(
                "Point",
                row.coordinates,
                {
                    "kind": "crossing",
                    "osm_node_id": row.osm_node_id,
                    "osm_version": row.osm_version,
                    "osm_tags": row.osm_tags,
                },
                f"node-{row.osm_node_id}",
            )
            for row in (network.crossings if network else [])
        ]
        points = [
            feature(
                "Point",
                observation.point,
                {
                    "kind": "observation",
                    "observation_id": observation.id,
                    "method": observation.method,
                    "confirmed": observation.confirmed,
                    "analysis_id": observation.assessment.source_analysis_id,
                    "media_id": observation.source_sha256[:32],
                    "captured_at": observation.captured_at.isoformat()
                    if observation.captured_at
                    else None,
                },
                observation.id,
            )
            for observation in observations
            if observation.point
            and (
                observation.snapshot_id is None or network and observation.snapshot_id == network.id
            )
        ]
        metadata = {
            "schema_version": 1,
            "methodology": METHOD,
            "site_id": site.id,
            "metric_crs": site.metric_crs,
            "project_kind": self.kind,
            "simulated": self.kind == "simulation",
        }
        if (site.candidate and site.candidate.osm_ref) or "openstreetmap.org" in site.source:
            metadata.update(attribution=CREDIT, license=OSM_LICENSE)
        if network:
            metadata.update(
                attribution=network.attribution, license=network.license, snapshot_id=network.id
            )
        return {
            "project_kind": self.kind,
            "site": site,
            "network": network.model_dump(exclude={"segments", "crossings"}) if network else None,
            "crossings": network.crossings if network else [],
            "snapshots": [
                {"id": item.id, "acquired_at": item.acquired_at, "segments": len(item.segments)}
                for item in self.networks(site)
            ],
            "observations": observations,
            "context": context.geojson() if context else None,
            "area": collection(base, **metadata),
            "roads": collection(roads + crossings, **metadata),
            "assessments": collection(assessments + crossings + points, **metadata),
            "segments": results,
        }
