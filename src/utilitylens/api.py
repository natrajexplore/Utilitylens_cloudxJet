"""FastAPI app, localhost only (Phase 4.1).

Security posture (SECURITY.md):
- Enforces loopback-only client addresses at the app boundary; `serve()` also refuses
  non-loopback binds (the data licence forbids serving data to anyone else).
- TrustedHost allow-list blocks DNS-rebinding attacks from malicious web pages.
- CORS allows only the local Vite dev server and no credentials. The one write route
  (PUT /api/zones/{map}) also checks the Origin and requires a JSON body, so a page on
  another site cannot submit to it.
- Strict security headers on every response; no server banner.
- The cache is opened read-only; inputs are validated before they reach a query, and
  every query binds values as parameters.

Routes are under /api. If the web app has been built (`web/dist`), it is served at /.
"""

from __future__ import annotations

import ipaddress
import json
import os
import re
from functools import lru_cache
from typing import Annotated

from fastapi import Body, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import __version__
from .config import REPO_ROOT, zones_path

RIOT_DISCLAIMER = (
    "UtilityLens isn't endorsed by Riot Games and doesn't reflect the views or opinions "
    "of Riot Games or anyone officially involved in producing or managing Riot Games "
    "properties. Riot Games, and all associated properties are trademarks or registered "
    "trademarks of Riot Games, Inc."
)

ALLOWED_HOSTS = ["127.0.0.1", "localhost", "[::1]"]
WEB_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]
SELF_ORIGINS = ["http://127.0.0.1:8000", "http://localhost:8000"]

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-site",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
    "Cache-Control": "no-store",
}
# The JSON API never serves HTML, except FastAPI's own /docs page (needs its CDN assets).
API_CSP = "default-src 'none'; frame-ancestors 'none'"
# The built web app: own scripts and styles only, images from itself (silhouette PNGs).
WEB_CSP = ("default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
           "script-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; "
           "frame-ancestors 'none'")

# Inputs: team ids and map names are short, plain strings.
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _.\-']{0,63}$")
_ZONE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _\-]{0,39}$")
SIDES = {"attacker", "defender"}
MAX_ZONES, MAX_POINTS = 40, 64
COORD_LIMIT = 1_000_000.0  # cm; real maps are a few hundred metres across


def _check_id(value: str, what: str) -> str:
    if not _ID_RE.fullmatch(value or ""):
        raise HTTPException(422, f"invalid {what}")
    return value


def _check_side(side: str | None) -> str | None:
    if side in (None, "", "all"):
        return None
    if side not in SIDES:
        raise HTTPException(422, "side must be attacker, defender or all")
    return side


def validate_zones(body: object) -> dict[str, list[list[float]]]:
    """{name: [[x, y], ...]} with sane sizes; raises ValueError with a short reason."""
    if not isinstance(body, dict):
        raise ValueError("expected an object of zone name → polygon")  # noqa: TRY004 - one 422 path
    if len(body) > MAX_ZONES:
        raise ValueError(f"at most {MAX_ZONES} zones")
    out: dict[str, list[list[float]]] = {}
    for name, poly in body.items():
        if not isinstance(name, str) or not _ZONE_NAME_RE.fullmatch(name):
            raise ValueError("zone names: letters, digits, space, - and _ (max 40)")
        if not isinstance(poly, list) or not 3 <= len(poly) <= MAX_POINTS:
            raise ValueError(f"zone {name!r}: 3 to {MAX_POINTS} points")
        pts = []
        for pt in poly:
            if (not isinstance(pt, list | tuple) or len(pt) != 2
                    or not all(isinstance(v, int | float) and not isinstance(v, bool)
                               and abs(v) < COORD_LIMIT for v in pt)):
                raise ValueError(f"zone {name!r}: points are [x, y] numbers")
            pts.append([float(pt[0]), float(pt[1])])
        out[name] = pts
    return out


def create_app(scout=None) -> FastAPI:
    from .scout import Scout
    from .store import CacheMissing

    app = FastAPI(title="UtilityLens", version=__version__)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=ALLOWED_HOSTS)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=WEB_ORIGINS,
        allow_methods=["GET", "PUT"],
        allow_headers=["Content-Type"],
        allow_credentials=False,
    )
    state = {"scout": scout}

    def sc() -> Scout:
        if state["scout"] is None:
            state["scout"] = Scout()
        return state["scout"]

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        client = request.client
        try:
            loopback = client is not None and ipaddress.ip_address(client.host).is_loopback
        except (TypeError, ValueError):
            loopback = False
        response = (await call_next(request) if loopback else
                    JSONResponse({"detail": "loopback clients only"}, status_code=403))
        response.headers.update(SECURITY_HEADERS)
        path = request.url.path
        if path.startswith(("/docs", "/redoc")):
            pass
        elif path.startswith(("/api", "/health")):
            response.headers["Content-Security-Policy"] = API_CSP
        else:
            response.headers["Content-Security-Policy"] = WEB_CSP
        return response

    @app.exception_handler(CacheMissing)
    async def cache_missing(_: Request, exc: CacheMissing):
        return JSONResponse({"detail": str(exc)}, status_code=503)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__, "disclaimer": RIOT_DISCLAIMER}

    @app.get("/api/summary")
    def summary() -> dict:
        return {"tables": sc().store.summary(), "disclaimer": RIOT_DISCLAIMER}

    @app.get("/api/teams")
    def teams() -> list[dict]:
        return sc().teams()

    @app.get("/api/teams/{team}/maps")
    def maps(team: str) -> list[dict]:
        return sc().maps(_check_id(team, "team"))

    @app.get("/api/teams/{team}/series")
    def series(team: str) -> list[dict]:
        return sc().series(_check_id(team, "team"))

    @app.get("/api/atlas")
    def atlas(team: str, map: str, side: str | None = None,
              kinds: Annotated[list[str] | None, Query()] = None,
              t_min: Annotated[float | None, Query(ge=-60, le=200)] = None,
              t_max: Annotated[float | None, Query(ge=-60, le=200)] = None,
              rounds: Annotated[str, Query(pattern="^(all|pistol|gun)$")] = "all",
              result: Annotated[str, Query(pattern="^(all|won|lost)$")] = "all") -> dict:
        return sc().atlas(_check_id(team, "team"), _check_id(map, "map"), _check_side(side),
                          [_check_id(k, "kind") for k in kinds or []] or None, t_min, t_max,
                          rounds, result)

    @app.get("/api/setups")
    def setups(team: str, map: str, side: str | None = None) -> dict:
        return sc().setups(_check_id(team, "team"), _check_id(map, "map"), _check_side(side))

    @app.get("/api/operator")
    def operator(team: str, map: str) -> dict:
        return sc().operator(_check_id(team, "team"), _check_id(map, "map"))

    @app.get("/api/drift")
    def drift(team: str, map: str, side: str | None = None,
              last_n: Annotated[int, Query(ge=1, le=20)] = 3, by_patch: bool = False) -> dict:
        return sc().drift_json(_check_id(team, "team"), _check_id(map, "map"),
                               _check_side(side), last_n, by_patch)

    @app.get("/api/counters")
    def counters(team: str, map: str, side: str | None = None) -> dict:
        return sc().counters(_check_id(team, "team"), _check_id(map, "map"), _check_side(side))

    @app.get("/api/dossier")
    def dossier(team: str, maps: Annotated[list[str] | None, Query(max_length=8)] = None) -> dict:
        return sc().dossier(_check_id(team, "team"),
                            [_check_id(m, "map") for m in maps] if maps else None)

    @lru_cache(maxsize=16)
    def _silhouette(map_name: str):
        from .silhouette import encode_png, silhouette

        xs, ys = sc().store.positions(map_name)
        r = silhouette(xs, ys)
        return encode_png(r.rgba), r.meta()

    @app.get("/api/silhouette/{map_name}.png")
    def silhouette_png(map_name: str) -> Response:
        png, _ = _silhouette(_check_id(map_name, "map"))
        return Response(png, media_type="image/png")

    @app.get("/api/silhouette/{map_name}.json")
    def silhouette_meta(map_name: str) -> dict:
        _, meta = _silhouette(_check_id(map_name, "map"))
        return meta

    @app.get("/api/zones/{map_name}")
    def get_zones(map_name: str) -> dict:
        from .scout import load_zones

        return load_zones().get(_check_id(map_name, "map"), {})

    @app.put("/api/zones/{map_name}")
    def put_zones(map_name: str, request: Request, body: Annotated[object, Body()]) -> dict:
        from .scout import load_zones

        origin = request.headers.get("origin")
        if origin is not None and origin not in WEB_ORIGINS + SELF_ORIGINS:
            raise HTTPException(403, "origin not allowed")
        if not (request.headers.get("content-type") or "").startswith("application/json"):
            raise HTTPException(415, "send JSON")
        name = _check_id(map_name, "map")
        try:
            zones = validate_zones(body)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        allz = load_zones()
        if zones:
            allz[name] = zones
        else:
            allz.pop(name, None)
        path = zones_path()
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(allz, indent=1), encoding="utf-8")
        tmp.replace(path)
        return {"map": name, "zones": len(zones)}

    web_dist = REPO_ROOT / "web" / "dist"
    if (web_dist / "index.html").is_file():
        from fastapi.staticfiles import StaticFiles

        app.mount("/", StaticFiles(directory=web_dist, html=True), name="web")

    return app


app = create_app()


def is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host.strip("[]")).is_loopback
    except ValueError:
        return False


def serve(host: str | None = None, port: int | None = None, reload: bool = False) -> None:
    host = host or os.environ.get("UTILITYLENS_HOST", "127.0.0.1")
    port = port or int(os.environ.get("UTILITYLENS_PORT", "8000"))
    if not is_loopback(host):
        raise SystemExit(
            f"Refusing to bind {host}: UtilityLens serves licensed GRID data and must stay "
            "on loopback (127.0.0.1 / ::1). See SECURITY.md."
        )
    import uvicorn

    uvicorn.run("utilitylens.api:app", host=host, port=port, reload=reload, server_header=False)


if __name__ == "__main__":
    import sys

    serve(reload="--reload" in sys.argv)
