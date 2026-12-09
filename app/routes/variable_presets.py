"""Variable Presets: GET and PUT /api/variable-presets/{form_id}, the presets Creator's Preview tab offers."""

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from app.auth import CurrentUser, can
from app.db import Db
from app.integration.stored_json import JsonBody, put

router = APIRouter()


# region sjs:variable-presets.server
@router.get("/api/variable-presets/{form_id}")
def load_presets(form_id: str, db: Db) -> Response:
    row = db.execute("SELECT json FROM variable_presets WHERE key = ?", (form_id,)).fetchone()
    return Response(row["json"] if row else "[]", media_type="application/json")


@router.put("/api/variable-presets/{form_id}", status_code=204)
def save_presets(form_id: str, presets: JsonBody, user: CurrentUser, db: Db) -> None:
    if not can(user, "edit-forms"):
        raise HTTPException(403, "You don't have editor rights: only editors can change forms")
    # Decode the raw body so that empty JSON objects stay objects
    put(db, "variable_presets", form_id, presets)
# endregion
