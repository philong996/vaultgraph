"""The app uvicorn runs (`vaultgraph serve`), built from the settings at start, so
`--reload` rebuilds it with any config change."""

from __future__ import annotations

import os

from fastapi import FastAPI

from vaultgraph.api.app import create_app
from vaultgraph.config import load_settings


def app() -> FastAPI:
    port = os.environ.get("VAULTGRAPH_API_PORT")
    return create_app(load_settings(), port=int(port) if port else None)
