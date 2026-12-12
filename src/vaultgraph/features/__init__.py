"""The feature functions: the read path every interface shares (docs/architecture.md).

One module per feature, named after its tab in `web/src/sections.ts`. The same name
is used for its Cypher (`queries/<name>/`), its API route (`api/routes/<name>.py`),
and its unit tests (`tests/unit/test_<name>.py`). `common` holds what several
features return. A feature may import another, downward only.
"""
