"""A throwaway Neo4j for the integration tests (`make test-integration`).

Connection settings come only from the container, never from `.env` or the
environment, so these tests can't reach the real database.
"""

from __future__ import annotations

import shutil

import pytest

from tests.conftest import FIXTURE_VAULT
from vaultgraph.config import Neo4jSettings

IMAGE = "neo4j:5.26-community"
PASSWORD = "integration-test"


@pytest.fixture(scope="session")
def neo4j_settings():
    from testcontainers.community.neo4j import Neo4jContainer

    container = (
        Neo4jContainer(IMAGE, password=PASSWORD)
        .with_env("NEO4J_dbms_usage__report_enabled", "false")
        # GDS for hub notes; the plugin is downloaded when the container starts.
        .with_env("NEO4J_PLUGINS", '["graph-data-science"]')
    )
    with container:
        settings = Neo4jSettings(
            _env_file=None, uri=container.get_connection_url(), user="neo4j", password=PASSWORD, database="neo4j"
        )
        yield settings


@pytest.fixture(scope="session")
def driver(neo4j_settings):
    from neo4j import GraphDatabase

    d = GraphDatabase.driver(neo4j_settings.uri, auth=(neo4j_settings.user, neo4j_settings.password))
    yield d
    d.close()


@pytest.fixture
def db(driver):
    """An empty database for each test."""
    driver.execute_query("MATCH (n) DETACH DELETE n")
    return driver


@pytest.fixture
def vault_settings(settings, neo4j_settings, tmp_path, db):
    """Settings for a copy of the fixture vault, synced into the empty test database."""
    vault = tmp_path / "vault"
    shutil.copytree(FIXTURE_VAULT, vault)
    return settings.model_copy(update={
        "vault": settings.vault.model_copy(update={"path": vault}),
        "output_dir": tmp_path / "out",
        "neo4j": neo4j_settings,
    })
