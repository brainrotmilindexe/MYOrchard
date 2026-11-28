"""MYOrchard API application."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .api import analytics, datasets, models, reports
from .core.config import FRONTEND_DIST, settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("myorchard")

app = FastAPI(
    title="MYOrchard API",
    version=settings.version,
    description=(
        "Universal agricultural and commercial data analytics platform. "
        "Upload structured data, profile and clean it, then run EDA, statistical tests, "
        "domain analytics, discovery, machine learning, simulation and reports."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(datasets.router)
app.include_router(analytics.router)
app.include_router(models.router)
app.include_router(reports.router)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "An unexpected server error occurred."})


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "app": settings.app_name,
        "version": settings.version,
        "limits": {
            "max_upload_mb": settings.max_upload_bytes // (1024 * 1024),
            "max_rows_per_table": settings.max_rows_per_table,
            "max_columns_per_table": settings.max_columns_per_table,
            "max_page_size": settings.max_page_size,
        },
    }


@app.get("/api/meta")
def meta() -> dict[str, Any]:
    from .services.agri import ACRE_TO_HECTARE

    return {
        "version": settings.version,
        "roles": [
            "identifier", "date", "boolean", "measure", "money", "price", "quantity",
            "area", "yield", "cost", "margin", "grade", "crop", "customer",
            "segment", "category", "text", "number",
        ],
        "cleaning_operations": [
            "drop_duplicates", "fill_missing", "drop_missing", "convert_type",
            "normalize_category", "clip_outliers", "rename_column",
            "strip_whitespace", "parse_dates", "reset_table",
        ],
        "report_kinds": sorted(["executive", "data_quality", "eda", "agriculture", "business", "insights", "model", "statistics"]),
        "constants": {"acre_to_hectare": ACRE_TO_HECTARE},
    }


if FRONTEND_DIST.exists() and (FRONTEND_DIST / "index.html").exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{full_path:path}")
    def spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found")
        candidate = FRONTEND_DIST / full_path
        if candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(FRONTEND_DIST / "index.html")
elif __name__ == "__main__":  # pragma: no cover
    logger.warning("Frontend build not found at %s; API only", FRONTEND_DIST)
