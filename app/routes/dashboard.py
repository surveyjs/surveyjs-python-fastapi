"""Analyze Results with Dashboard: GET /api/responses, the stored documents of one form, filtered and paged."""

import json
from typing import Annotated

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse, Response

from app.db import Db

router = APIRouter()


# region sjs:dashboard.server
@router.get("/api/responses")
def responses(
    db: Db,
    form_id: Annotated[str, Query(alias="formId")] = "",
    include_created_at: Annotated[bool, Query(alias="includeCreatedAt")] = False,
    since: Annotated[str, Query(alias="from")] = "1970-01-01",
    to: str = "",
    limit: int = 500,
    offset: int = 0,
) -> Response:
    rows = db.execute(
        "SELECT data, created_at FROM responses WHERE form_id = ? AND created_at >= ?"
        " AND (? = '' OR substr(created_at, 1, 10) <= ?) ORDER BY created_at, id LIMIT ? OFFSET ?",
        (form_id, since, to, to, min(max(limit, 1), 5000), max(offset, 0)),
    ).fetchall()

    # Return submission dates alongside the answers for Dashboard's date filter
    if include_created_at:
        return JSONResponse([{"data": json.loads(row["data"]), "createdAt": row["created_at"]} for row in rows])
    # Reuse the stored JSON text when returning answers alone
    return Response("[" + ",".join(row["data"] for row in rows) + "]", media_type="application/json")
# endregion
