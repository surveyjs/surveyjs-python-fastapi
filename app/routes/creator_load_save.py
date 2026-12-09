"""Load and Save Form JSON Schemas: PUT /api/forms/{id} stores a definition from Survey Creator.

GET /api/forms/{id} is in load_definition_variables_data.py: Creator reads its .definition. This file holds
only the PUT, so app/main.py can include lint_definition.py in its place when LINT_DEFINITIONS=true.
"""

from fastapi import APIRouter, HTTPException

from app.auth import CurrentUser, can
from app.db import Db
from app.integration.stored_json import JsonBody, put

router = APIRouter()


# region sjs:creator-load-save.server
@router.put("/api/forms/{id}", status_code=204)
def save_form(id: str, definition: JsonBody, user: CurrentUser, db: Db) -> None:
    if not can(user, "edit-forms"):
        raise HTTPException(403, "You don't have editor rights: only editors can change forms")
    # Decode the raw body so that empty JSON objects stay objects
    put(db, "forms", id, definition)
# endregion
