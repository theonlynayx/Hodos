"""Authenticated geographic study, acquisition, association and export endpoints."""

import csv
import io
import json
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool
from starlette.responses import Response

from hodos.analysis_jobs import AnalysisJobs
from hodos.analytics import calculate
from hodos.assessment import assess
from hodos.detection_types import AnalysisResult
from hodos.geo_assessment import (
    AssociationInput,
    Key,
    Observation,
    aggregate,
    check_association,
    compare,
)
from hodos.geo_store import GEOCODE_POLICY, GeographyStore
from hodos.geography import GeographicError, SiteInput, fingerprint
from hodos.research import now

MAX_PHOTO = 8 * 1024**2


class Search(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=3, max_length=160, pattern=r"\S")
    country: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")


class SegmentSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    site: Key
    snapshot: Key
    segment: Key


class Pair(BaseModel):
    model_config = ConfigDict(extra="forbid")
    left: SegmentSelection
    right: SegmentSelection


def summary_csv(rows) -> str:
    fields = (
        "segment_id",
        "site_id",
        "snapshot_id",
        "state",
        "observations",
        "eligible_seconds",
        "coverage",
        "completeness",
        "srri",
        "srri_lower",
        "srri_upper",
        "dqi",
        "dqi_lower",
        "dqi_upper",
        "attribution",
        "missing_indicators",
        "detail_json",
    )
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields)
    writer.writeheader()
    for item in rows:
        row = item.model_dump()
        row["observations"] = len(item.observations)
        row["missing_indicators"] = " ".join(item.missing_indicators)
        row["srri_lower"], row["srri_upper"] = item.srri_bounds or (None, None)
        row["dqi_lower"], row["dqi_upper"] = item.dqi_bounds or (None, None)
        row["attribution"] = "© OpenStreetMap contributors (ODbL)"
        row["detail_json"] = item.model_dump_json()
        writer.writerow({key: row.get(key) for key in fields})
    return stream.getvalue()


def geographic_router(jobs: AnalysisJobs) -> APIRouter:
    store = GeographyStore(jobs.root)
    router = APIRouter(prefix="/v1/geography")

    def mapped(operation, *args):
        try:
            return operation(*args)
        except GeographicError as exc:
            code = str(exc)
            status = 503 if code in {"geocoder_unavailable", "network_unavailable"} else 422
            raise HTTPException(status, code) from None
        except (KeyError, FileNotFoundError):
            raise HTTPException(404, "geography_unknown") from None
        except OSError:
            raise HTTPException(507, "storage_floor") from None
        except ValueError:
            raise HTTPException(422, "geography_configuration") from None

    @router.get("/sites")
    def sites():
        return {
            "sites": store.sites(),
            "geocoder_enabled": bool(store.geocoder),
            "geocoder_policy": GEOCODE_POLICY,
        }

    @router.post("/sites", status_code=201)
    def create_site(options: SiteInput):
        return mapped(store.new_site, options)

    @router.post("/search")
    def search(options: Search):
        return mapped(store.search, options.query, options.country)

    @router.get("/sites/{key}")
    def state(key: Key, snapshot: Key | None = None):
        return mapped(store.state, mapped(store.site, key), snapshot)

    @router.post("/sites/{key}/network")
    def acquire(key: Key, refresh: bool = False):
        site = mapped(store.site, key)
        network, outcome = mapped(store.acquire, site, refresh)
        return {"snapshot_id": network.id, "segments": len(network.segments), "outcome": outcome}

    @router.post("/photo-gps")
    async def photo_gps(request: Request):
        data = bytearray()
        async for part in request.stream():
            if len(data) + len(part) > MAX_PHOTO:
                raise HTTPException(413, "geo_photo_limit")
            data.extend(part)
        return await run_in_threadpool(store.register_photo, bytes(data))

    def association(key: str, options: AssociationInput):
        site = store.site(key)
        network = store.network(site, options.snapshot_id) if options.snapshot_id else None
        path = jobs.result(options.analysis_id)
        result = AnalysisResult.model_validate_json(path.read_bytes())
        if result.source is None:
            raise GeographicError("source_unavailable")
        analytics = calculate(result)
        report = assess(analytics, options.configuration)
        gps = store.gps(result.source.sha256) if options.method == "metadata" else None
        point = check_association(options, site, network, gps)
        key = fingerprint([site.id, options.model_dump(mode="json"), point, report.id])[:32]
        observation = Observation(
            id=key,
            site_id=site.id,
            snapshot_id=options.snapshot_id,
            segment_ids=options.segment_ids,
            method=options.method,
            point=point,
            reference=options.reference,
            confirmed=options.confirmed,
            location_quality=(
                options.method
                if options.method in ("unknown", "approximate", "illustrative")
                else "reviewed"
                if options.confirmed
                else "unverified"
            ),
            context=options.context,
            captured_at=options.captured_at,
            recorded_at=now(),
            source_sha256=result.source.sha256,
            media_seconds=result.source.duration_seconds,
            class_scope=analytics.source_class_ids,
            sample_hz=analytics.configuration.get("sample_hz"),
            assessment=report,
        )
        store.put("observation", key, site.id, observation)
        return Observation.model_validate_json(store.get("observation", key))

    @router.post("/sites/{key}/observations", status_code=201)
    def link(key: Key, options: AssociationInput):
        return mapped(association, key, options)

    def selection(options: SegmentSelection):
        site = store.site(options.site)
        net = store.network(site, options.snapshot)
        if net is None:
            raise KeyError(options.snapshot)
        segment = next((row for row in net.segments if row.id == options.segment), None)
        if segment is None:
            raise KeyError(options.segment)
        return aggregate(segment, store.observations(site))

    @router.post("/compare")
    def comparisons(options: Pair):
        return compare(mapped(selection, options.left), mapped(selection, options.right))

    @router.get("/sites/{key}/export")
    def export(
        key: Key,
        format: Annotated[
            Literal["area", "roads", "assessments", "project", "csv"], Field()
        ] = "project",
        snapshot: Key | None = None,
    ):
        site = mapped(store.site, key)
        data = mapped(store.state, site, snapshot)
        if format == "csv":
            return Response(summary_csv(data["segments"]), media_type="text/csv")
        if format == "project":
            data = {"schema_version": 1, **data, "network_history": store.networks(site)}
        else:
            data = data[format]
        return Response(
            json.dumps(jsonable_encoder(data), ensure_ascii=False, allow_nan=False),
            media_type="application/json" if format == "project" else "application/geo+json",
        )

    return router
