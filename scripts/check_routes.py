"""Lists every route of the merged app and fails if two routes share a method and path.

Run from the project root:  python scripts\\check_routes.py
Two routes with the same method + path would mean one half silently hides the other (FastAPI uses the first one).
"""
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # project root, for `backend.main`

from fastapi.routing import APIRoute  # noqa: E402

from backend.main import app  # noqa: E402



def api_routes(routes, prefix=""):
    """Yields (full path, route). Newer FastAPI keeps each included router as one nested object
    (with its include prefix) instead of copying its routes into app.routes, so walk into those too."""
    for route in routes:
        if isinstance(route, APIRoute):
            yield prefix + route.path, route
        elif hasattr(route, "original_router"):
            yield from api_routes(route.original_router.routes, prefix + route.include_context.prefix)
        # anything else: /docs, /openapi.json, ...: FastAPI's own pages


seen = defaultdict(list)
for path, route in api_routes(app.routes):
    owner = route.endpoint.__module__
    for method in sorted(route.methods - {"HEAD"}):
        seen[(method, path)].append(owner)

# Cross-check: OpenAPI (what /docs shows) must have the same paths.
documented = {(m.upper(), path) for path, ops in app.openapi()["paths"].items() for m in ops}
if documented != set(seen):
    print("MISMATCH with /docs:", sorted(documented ^ set(seen)))
    sys.exit(1)

for (method, path), owners in sorted(seen.items(), key=lambda kv: (kv[0][1], kv[0][0])):
    print(f"{method:6} {path:45} {', '.join(owners)}")

duplicates = {key: owners for key, owners in seen.items() if len(owners) > 1}
print(f"\n{len(seen)} routes from {len({o for owners in seen.values() for o in owners})} modules.")
if duplicates:
    for (method, path), owners in duplicates.items():
        print(f"DUPLICATE: {method} {path} in {', '.join(owners)}")
    sys.exit(1)
print("No duplicate method + path.")
