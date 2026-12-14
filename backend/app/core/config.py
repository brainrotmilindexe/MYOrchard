"""Central configuration for the MYOrchard backend.

All tunable limits live here so that the documented resource limits in
``docs/LIMITATIONS.md`` have exactly one source of truth.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[3]
FRONTEND_DIST = BASE_DIR / "frontend" / "dist"


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


@dataclass(frozen=True)
class Settings:
    """Runtime settings, overridable through environment variables."""

    app_name: str = "MYOrchard"
    version: str = "2.0.0"
    storage_dir: Path = field(
        default_factory=lambda: Path(
            os.environ.get("MYORCHARD_STORAGE_DIR", BASE_DIR / "storage")
        )
    )
    # Upload limits
    max_upload_bytes: int = field(
        default_factory=lambda: _env_int("MYORCHARD_MAX_UPLOAD_MB", 100) * 1024 * 1024
    )
    max_rows_per_table: int = field(
        default_factory=lambda: _env_int("MYORCHARD_MAX_ROWS", 2_000_000)
    )
    max_columns_per_table: int = 300
    csv_chunk_size: int = 100_000
    allowed_extensions: tuple[str, ...] = (".csv", ".xlsx", ".xls", ".xlsm", ".json", ".parquet")
    # Analytics defaults
    default_page_size: int = 50
    max_page_size: int = 500
    max_correlation_columns: int = 40
    min_rows_for_modelling: int = 30
    cv_folds: int = 5
    random_state: int = 42
    duckdb_memory_limit: str = "512MB"

    @property
    def db_path(self) -> Path:
        return self.storage_dir / "myorchard.db"

    @property
    def datasets_dir(self) -> Path:
        return self.storage_dir / "datasets"

    @property
    def reports_dir(self) -> Path:
        return self.storage_dir / "reports"

    @property
    def models_dir(self) -> Path:
        return self.storage_dir / "models"

    @property
    def uploads_tmp_dir(self) -> Path:
        return self.storage_dir / "tmp"

    def ensure_dirs(self) -> None:
        for path in (
            self.storage_dir,
            self.datasets_dir,
            self.reports_dir,
            self.models_dir,
            self.uploads_tmp_dir,
        ):
            path.mkdir(parents=True, exist_ok=True)


settings = Settings()
settings.ensure_dirs()
