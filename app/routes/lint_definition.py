"""Lint JSON Schemas: PUT /api/forms/{id} linted by the SurveyJS service before it is stored.

app/main.py includes this file in place of creator_load_save.py when LINT_DEFINITIONS=true.
"""

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse, Response

from app.auth import CurrentUser, can
from app.db import Db
from app.integration.stored_json import JsonBody, put
from app.integration.surveyjs_service import SurveyJs

router = APIRouter()


# region sjs:lint-definition.server
@router.put("/api/forms/{id}", status_code=204, response_model=None)
async def save_linted_form(id: str, definition: JsonBody, user: CurrentUser, db: Db, surveyjs: SurveyJs) -> Response | None:
    if not can(user, "edit-forms"):
        raise HTTPException(403, "You don't have editor rights: only editors can change forms")
    # Decode the raw body so that empty JSON objects stay objects
    lint = await surveyjs.post("/schema", definition, timeout=10)
    answer = surveyjs.json_of(lint)
    if lint.status_code == 422 and isinstance(answer, dict) and {"errors", "warnings"} <= answer.keys():
        return JSONResponse(answer, status_code=422)
    # Save when the linter reports a clean result or warnings only
    warnings_only = lint.status_code == 200 and isinstance(answer, dict) and list(answer) == ["warnings"]
    if not warnings_only and (lint.status_code != 200 or answer != {}):
        surveyjs.unexpected("/schema", lint)

    put(db, "forms", id, definition)
    return JSONResponse({"warnings": answer["warnings"]}) if warnings_only else None
# endregion
