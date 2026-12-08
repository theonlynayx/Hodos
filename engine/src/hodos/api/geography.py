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
from hodos.geo_store import photo_location
from hodos.geography import GeographicError, SiteInput, fingerprint
from hodos.media_previews import IMAGE_EXTENSIONS
from hodos.projects import ProjectSessions
from hodos.research import now

MAX_PHOTO = 8 * 1024**2


class Search(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=3, max_length=160, pattern=r"\S")
    country: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")


class ProviderPreference(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    online_search: bool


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
        "simulated",
        "simulated_observations",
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
        row["simulated_observations"] = len(item.simulated_observations)
        row["missing_indicators"] = " ".join(item.missing_indicators)
        row["srri_lower"], row["srri_upper"] = item.srri_bounds or (None, None)
        row["dqi_lower"], row["dqi_upper"] = item.dqi_bounds or (None, None)
        row["attribution"] = "© OpenStreetMap contributors (ODbL)"
        row["detail_json"] = item.model_dump_json()
        writer.writerow({key: row.get(key) for key in fields})
    return stream.getvalue()


def geographic_router(sessions: ProjectSessions) -> APIRouter:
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
            "sites": sessions.geography.sites(),
        } | sessions.geography.provider_state()

    @router.get("/provider")
    def provider():
        return sessions.geography.provider_state()

    @router.post("/provider")
    def set_provider(options: ProviderPreference):
        return mapped(sessions.geography.set_online_search, options.online_search)

    @router.post("/sites", status_code=201)
    def create_site(options: SiteInput):
        return mapped(sessions.geography.new_site, options)

    @router.post("/search")
    def search(options: Search):
        return mapped(sessions.geography.search, options.query, options.country)

    @router.get("/sites/{key}")
    def state(key: Key, snapshot: Key | None = None):
        return mapped(sessions.geography.state, mapped(sessions.geography.site, key), snapshot)

    @router.post("/sites/{key}/context")
    def acquire_context(key: Key):
        store = sessions.geography
        context, outcome = mapped(store.acquire_context, mapped(store.site, key))
        return {"outcome": outcome, "features": len(context.features)}

    @router.post("/sites/{key}/network")
    def acquire(key: Key, refresh: bool = False):
        site = mapped(sessions.geography.site, key)
        network, outcome = mapped(sessions.geography.acquire, site, refresh)
        return {"snapshot_id": network.id, "segments": len(network.segments), "outcome": outcome}

    @router.post("/photo-gps")
    async def photo_gps(request: Request):
        data = bytearray()
        async for part in request.stream():
            if len(data) + len(part) > MAX_PHOTO:
                raise HTTPException(413, "geo_photo_limit")
            data.extend(part)
        return await run_in_threadpool(sessions.geography.register_photo, bytes(data))

    @router.post("/analyses/{key}/photo-gps")
    def project_photo_gps(key: Key):
        project = sessions.project
        if project is None:
            raise HTTPException(409, "project_required")
        media = project.analysis_media(key)
        if media is None:
            raise HTTPException(404, "geography_unknown")
        if media.extension not in IMAGE_EXTENSIONS:
            return {"sha256": media.sha256, "point": None, "state": "unknown"}
        path = project.media_path(media)
        if path is None or project.media_state(media) != "verified":
            raise HTTPException(409, "media_missing")
        point = photo_location(path)
        if project.media_state(media) != "verified":
            raise HTTPException(409, "media_changed")
        return sessions.geography.record_photo_location(media.sha256, point)

    def association(key: str, options: AssociationInput):
        site = sessions.geography.site(key)
        network = (
            sessions.geography.network(site, options.snapshot_id) if options.snapshot_id else None
        )
        path = sessions.jobs.result(options.analysis_id)
        result = AnalysisResult.model_validate_json(path.read_bytes())
        if result.source is None:
            raise GeographicError("source_unavailable")
        analytics = calculate(result)
        report = assess(analytics, options.configuration)
        gps = sessions.geography.gps(result.source.sha256) if options.method == "metadata" else None
        point = check_association(
            options, site, network, gps, simulated=sessions.geography.kind == "simulation"
        )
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
                if options.method in ("unknown", "approximate", "illustrative", "simulated")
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
        if sessions.project:
            sessions.project.save_products(analytics, report, observation)
        else:
            sessions.geography.put("observation", key, site.id, observation)
        return Observation.model_validate_json(sessions.geography.get("observation", key))

    @router.post("/sites/{key}/observations", status_code=201)
    def link(key: Key, options: AssociationInput):
        return mapped(association, key, options)

    def selection(options: SegmentSelection):
        site = sessions.geography.site(options.site)
        net = sessions.geography.network(site, options.snapshot)
        if net is None:
            raise KeyError(options.snapshot)
        segment = next((row for row in net.segments if row.id == options.segment), None)
        if segment is None:
            raise KeyError(options.segment)
        return aggregate(
            segment,
            sessions.geography.observations(site),
            simulated=sessions.geography.kind == "simulation",
        )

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
        site = mapped(sessions.geography.site, key)
        data = mapped(sessions.geography.state, site, snapshot)
        if format == "csv":
            return Response(summary_csv(data["segments"]), media_type="text/csv")
        if format == "project":
            data = {
                "schema_version": 1,
                **data,
                "network_history": sessions.geography.networks(site),
            }
        else:
            data = data[format]
        return Response(
            json.dumps(jsonable_encoder(data), ensure_ascii=False, allow_nan=False),
            media_type="application/json" if format == "project" else "application/geo+json",
        )

    return router
