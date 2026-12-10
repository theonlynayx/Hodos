import secrets

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from hodos import __version__
from hodos.api.app import create_app
from hodos.core.capabilities import GpuCapability
from hodos.core.config import EngineSettings

ORIGIN = "http://127.0.0.1:1420"


@pytest.fixture
def settings():
    return EngineSettings.model_validate({"origin": ORIGIN, "token": secrets.token_urlsafe(32)})


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings), base_url="http://127.0.0.1") as http:
        yield http


@pytest.fixture
def auth(settings):
    return {"Authorization": f"Bearer {settings.token.get_secret_value()}"}


@pytest.mark.parametrize(
    ("updates", "error"),
    [
        ({"origin": "http://localhost:1420"}, "origin"),
        ({"origin": "*"}, "origin"),
        ({"token": "weak"}, "token"),
        ({"token": "x" * 33 + "\r\n"}, "token"),
        ({"bind": "0.0.0.0"}, "bind"),
    ],
)
def test_settings_reject_unsafe_configuration(settings, updates, error):
    raw = {"origin": settings.origin, "token": settings.token.get_secret_value()}
    with pytest.raises(ValidationError, match=error):
        EngineSettings.model_validate(raw | updates)


def test_credential_masked(settings):
    assert settings.token.get_secret_value() not in repr(settings)


@pytest.mark.parametrize("path", ["health", "version", "capabilities"])
def test_credential_required(client, path):
    response = client.get(f"/v1/{path}")
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_duplicate_or_invalid_credentials_fail(client, auth):
    assert client.get("/v1/health", headers={"Authorization": "Bearer invalid"}).status_code == 401
    duplicate = [*auth.items(), *auth.items()]
    assert client.get("/v1/health", headers=duplicate).status_code == 401


def test_loopback_host_is_required(client, auth):
    assert client.get("/v1/health", headers=auth | {"Host": "example.com"}).status_code == 400


def test_invalid_request_does_not_echo_private_input(client, auth):
    response = client.post(
        "/v1/projects/lifecycle/open", headers=auth, json={"private": "protected fixture"}
    )
    assert response.status_code == 422
    assert response.json() == {"detail": "invalid_request"}


def test_valid_health_and_version(client, auth):
    response = client.get("/v1/health", headers=auth | {"Origin": ORIGIN})
    assert response.json() == {"status": "ok"}
    assert response.headers["Access-Control-Allow-Origin"] == ORIGIN
    assert response.headers["Cache-Control"] == "no-store"
    assert client.get("/v1/version", headers=auth).json() == {"engine": __version__, "api": 1}
    assert client.get("/openapi.json", headers=auth).status_code == 404


@pytest.mark.parametrize("origin", ["null", "http://example.com", "http://127.0.0.1:1421"])
def test_unapproved_browser_origin_is_rejected(client, auth, origin):
    response = client.get("/v1/health", headers=auth | {"Origin": origin})
    assert response.status_code == 403
    assert "access-control-allow-origin" not in response.headers


def test_preflight_allows_configured_reads_and_local_analysis_writes(client):
    headers = {
        "Origin": ORIGIN,
        "Access-Control-Request-Method": "GET",
        "Access-Control-Request-Headers": "Authorization",
    }
    assert client.options("/v1/health", headers=headers).status_code == 200
    assert (
        client.options(
            "/v1/health", headers=headers | {"Access-Control-Request-Method": "DELETE"}
        ).status_code
        == 400
    )
    assert (
        client.options("/v1/health", headers=headers | {"Origin": "http://example.com"}).status_code
        == 400
    )


def test_capability_response_and_sanitized_errors(client, auth, monkeypatch):
    monkeypatch.setattr(
        "hodos.core.capabilities.probe_gpu", lambda: GpuCapability(status="torch_not_installed")
    )
    response = client.get("/v1/capabilities", headers=auth)
    assert response.status_code == 200
    assert response.json()["gpu"]["status"] == "torch_not_installed"
    assert response.json()["memory_total_bytes"] > 0

    def fail():
        raise ValueError("private diagnostics")

    monkeypatch.setattr("hodos.api.app.collect_capabilities", fail)
    response = client.get("/v1/capabilities", headers=auth)
    assert response.status_code == 500
    assert response.json() == {"detail": "engine_error"}
