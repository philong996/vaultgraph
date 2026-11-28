"""The API without Neo4j: Host check, CORS, errors, the / route, and the OpenAPI schema."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from neo4j.exceptions import ServiceUnavailable

from tests.conftest import TESTS
from vaultgraph.api import openapi
from vaultgraph.api.app import create_app

WEB = "http://127.0.0.1:5173"
OPENAPI_JSON = TESTS.parent / "web" / "openapi.json"


class DownClient:
    """A GraphClient whose Neo4j is unreachable."""

    def verify(self):
        raise ServiceUnavailable("down")

    def run_named(self, *a, **kw):
        raise ServiceUnavailable("down")

    run_cypher = run_named


@pytest.fixture
def api(settings):
    with TestClient(create_app(settings, client=DownClient()), base_url=f"http://127.0.0.1:{settings.api.port}") as c:
        yield c


def test_root_points_to_the_web_app(api):
    assert api.get("/").json() == {"api": "/api", "docs": "/docs", "web": WEB}


@pytest.mark.parametrize("host", ["127.0.0.1:{port}", "localhost:{port}"])
def test_own_hosts_are_allowed(api, settings, host):
    assert api.get("/", headers={"Host": host.format(port=settings.api.port)}).status_code == 200


@pytest.mark.parametrize("host", ["evil.example:{port}", "127.0.0.1:1", "localhost"])
def test_other_hosts_are_rejected(api, settings, host):
    assert api.get("/", headers={"Host": host.format(port=settings.api.port)}).status_code == 400


def test_cors_allows_the_web_app_origin(api):
    pre = api.options("/api/health", headers={"Origin": WEB, "Access-Control-Request-Method": "GET"})
    assert pre.status_code == 200 and pre.headers["access-control-allow-origin"] == WEB
    assert api.get("/", headers={"Origin": WEB}).headers["access-control-allow-origin"] == WEB


def test_cors_ignores_other_origins(api):
    r = api.get("/", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in r.headers
    pre = api.options("/api/health", headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "GET"})
    assert "access-control-allow-origin" not in pre.headers


def test_cors_allows_only_get(api):
    pre = api.options("/api/health", headers={"Origin": WEB, "Access-Control-Request-Method": "POST"})
    assert pre.status_code == 400


def test_neo4j_down_is_503_with_cors_and_health_still_answers(api):
    r = api.get("/api/knowledge/orphans", headers={"Origin": WEB})
    assert r.status_code == 503
    assert "Neo4j is not reachable" in r.json()["detail"]
    assert r.headers["access-control-allow-origin"] == WEB
    h = api.get("/api/health")
    assert h.status_code == 200 and h.json()["neo4j"] is False and "not reachable" in h.json()["error"]


def test_bad_parameters_are_422(api):
    assert api.get("/api/neighbourhood", params={"path": "a.md", "hops": 3}).status_code == 422
    assert api.get("/api/search", params={"q": "x", "mode": "other"}).status_code == 422


def test_every_route_is_get_only():
    app = create_app(openapi.Settings(vault=openapi.VaultConfig(path=TESTS)))
    for path, ops in app.openapi()["paths"].items():
        assert set(ops) == {"get"}, path


def test_openapi_schema_matches_web_openapi_json():
    """Changing a response model needs `npm run gen:api` in web/, so the app's types follow."""
    assert json.loads(OPENAPI_JSON.read_text(encoding="utf-8")) == openapi.schema(), (
        "web/openapi.json is out of date: run `npm run gen:api` in web/"
    )
