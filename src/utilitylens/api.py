"""FastAPI app, localhost only. Data endpoints are built in Phase 4.1.

Security posture (SECURITY.md):
- Binds to loopback only; `serve()` refuses any other host (the data licence forbids
  serving GRID data or derived aggregates to anyone else).
- TrustedHost allow-list blocks DNS-rebinding attacks from malicious web pages.
- CORS allows only the local Vite dev server, read-only methods, no credentials.
- Strict security headers on every response; no server banner.
"""

from __future__ import annotations

import ipaddress
import os

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import __version__

RIOT_DISCLAIMER = (
    "UtilityLens isn't endorsed by Riot Games and doesn't reflect the views or opinions "
    "of Riot Games or anyone officially involved in producing or managing Riot Games "
    "properties. Riot Games, and all associated properties are trademarks or registered "
    "trademarks of Riot Games, Inc."
)

ALLOWED_HOSTS = ["127.0.0.1", "localhost", "[::1]"]
WEB_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]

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


def create_app() -> FastAPI:
    app = FastAPI(title="UtilityLens", version=__version__)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=ALLOWED_HOSTS)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=WEB_ORIGINS,
        allow_methods=["GET"],
        allow_headers=[],
        allow_credentials=False,
    )

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.update(SECURITY_HEADERS)
        if not request.url.path.startswith(("/docs", "/redoc")):
            response.headers["Content-Security-Policy"] = API_CSP
        return response

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__, "disclaimer": RIOT_DISCLAIMER}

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
