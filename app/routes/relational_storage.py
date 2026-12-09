"""Use Relational Storage: POST /api/claims keeps the original JSON and its version, then copies the stable
answer keys (valueName) into the claims columns, in one transaction."""

from fastapi import APIRouter, HTTPException

from app.db import Db, transaction
from app.integration.stored_json import JsonBody, insert_response

router = APIRouter()


# region sjs:relational-storage.server
@router.post("/api/claims", status_code=201)
def save_claim(body: JsonBody, db: Db) -> dict[str, int]:
    # Decode the raw body so that empty JSON objects stay objects
    if not isinstance(body, dict) or body.get("data") is None or body.get("definitionVersion") is None:
        raise HTTPException(400, "Expected { data, definitionVersion }")
    data = body["data"]

    # Save the full response and its queryable columns in one transaction
    with transaction(db):
        id = insert_response(db, "claim", data, body["definitionVersion"])
        db.execute(
            "INSERT INTO claims (response_id, customer_email, amount) VALUES (?, ?, ?)",
            (id, data.get("customer_email") if isinstance(data, dict) else None,
             data.get("amount") if isinstance(data, dict) else None),
        )

    return {"id": id}
# endregion
