from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pathlib import Path
from app.routers import circrna, download, source_release
from app.public_output import PublicOutputMiddleware, error_payload
from fastapi.responses import JSONResponse


@asynccontextmanager
async def lifespan(app: FastAPI):
    import asyncio, logging

    try:
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, source_release.summary)
        logging.info("Catalog summary is available")
    except Exception as e:
        logging.warning("Catalog summary unavailable at startup (%s)", type(e).__name__)
    yield


app = FastAPI(
    lifespan=lifespan,
    title="CRITIC",
    description="Circular RNA Interaction and Transcript Isoform Catalog. Candidate ceRNA axes use eligible source annotations; circRNA contact evidence and miRNA–mRNA assay evidence remain distinct.",
    version="1.0.0",
    contact={"name": "Dongguk University", "email": "hambokk1219@dgu.ac.kr"},
)
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"]
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response: Response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


app.add_middleware(PublicOutputMiddleware)

@app.exception_handler(Exception)
async def public_server_error(request, exc):
    return JSONResponse(error_payload(500, None), status_code=500)

app.include_router(source_release.router)
app.include_router(circrna.router)
from app.routers import search

app.include_router(search.router)
from app.routers import custom_export

app.include_router(custom_export.router)
app.get("/api/stats/summary")(source_release.summary)
app.include_router(download.router)


@app.get("/health")
def health():
    from app.database import get_db

    with get_db() as cur:
        cur.execute(
            "SELECT current_database() AS database, current_setting('transaction_read_only') AS read_only"
        )
        identity = dict(cur.fetchone())
        from app.identifiers import release_metadata

        identity["candidate_metadata"] = release_metadata(cur)
        from app.routers.axis_filters import prepare, MAIN, RESTRICTED

        for release_id in (MAIN, RESTRICTED):
            prepare(cur, release_id=release_id)
    return {
        "status": "ok",
        "project": "CRITIC",
        "full_name": "Circular RNA Interaction and Transcript Isoform Catalog",
        "version": "1.0.0",
        "release_ready": True,
        "active_release": MAIN,
        "releases": {"main": MAIN, "restricted": RESTRICTED},
        **identity,
    }


import os as _os

WEB_ROOT = Path(__file__).resolve().parents[2]
BUILD_DIR = Path(_os.environ.get("FRONTEND_BUILD_DIR", "frontend/build")).expanduser()
if not BUILD_DIR.is_absolute():
    BUILD_DIR = WEB_ROOT / BUILD_DIR
if (BUILD_DIR / "static").exists():
    app.mount("/static", StaticFiles(directory=str(BUILD_DIR / "static")), name="static")

    html_files = StaticFiles(directory=str(BUILD_DIR))

    @app.get("/{full_path:path}")
    async def serve_react(full_path: str, request: Request):
        from fastapi import HTTPException

        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(404, "API route not found")
        asset = (BUILD_DIR / full_path).resolve()
        if not asset.is_relative_to(BUILD_DIR.resolve()):
            raise HTTPException(404, "Asset not found")
        if asset.is_file() and asset.suffix.lower() != ".html":
            return FileResponse(str(asset))
        if not asset.is_file() and (
            full_path.startswith("assets/")
            or (Path(full_path).suffix and not full_path.startswith("circrna/"))
        ):
            raise HTTPException(404, "Asset not found")
        # StaticFiles retains validators and conditional 304 handling for HTML.
        html_path = full_path if asset.is_file() else "index.html"
        response = await html_files.get_response(html_path, request.scope)
        response.headers["Cache-Control"] = "no-cache"
        return response
