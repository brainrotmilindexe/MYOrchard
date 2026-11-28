"""Workspace isolation.

MYOrchard is a single-tenant-per-browser application: the browser generates a
random workspace key, stores it locally and sends it in the ``X-Workspace-Key``
header. The server hashes the key and uses the digest as ``owner_id``; every
dataset query is filtered by that digest, so one workspace can never read or
delete another workspace's data.

This is deliberately *not* presented as full authentication (no password, no
identity provider). It provides data isolation for a locally hosted analysis
tool; production multi-user deployment would replace it with real accounts.
See docs/SECURITY.md.
"""

from __future__ import annotations

import hashlib
import re

from fastapi import Header, HTTPException, status

_KEY_PATTERN = re.compile(r"^[A-Za-z0-9\-_]{16,128}$")


def owner_id_from_key(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


async def require_workspace(
    x_workspace_key: str | None = Header(default=None, alias="X-Workspace-Key"),
) -> str:
    """FastAPI dependency returning the caller's owner id."""
    if not x_workspace_key or not _KEY_PATTERN.match(x_workspace_key):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=(
                "A valid X-Workspace-Key header is required. The web client "
                "creates one automatically."
            ),
        )
    return owner_id_from_key(x_workspace_key)


def assert_owned(owner_id: str, dataset_owner: str) -> None:
    if owner_id != dataset_owner:
        # 404 rather than 403: do not reveal that another workspace's dataset exists.
        raise HTTPException(status_code=404, detail="Dataset not found")
