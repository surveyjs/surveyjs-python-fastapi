"""Add, Edit, and Delete Records: POST /api/orders, PATCH and DELETE /api/orders/{id}. The list reads with
GET /api/orders (app/routes/records_load.py) and writes one record at a time here."""

from typing import Any

from fastapi import APIRouter, HTTPException

from app.db import Db
from app.integration.orders import insert, order_values, today, update
from app.integration.stored_json import JsonOrNone

router = APIRouter()


# region sjs:records-edit.server
@router.post("/api/orders", status_code=201)
def add_order(body: JsonOrNone, db: Db) -> dict[str, Any]:
    values = order_values(body)
    order = insert(db, {"ordered_on": today(), "status": "new", **values})
    # Return the saved order so that the matrix can use its assigned ID
    return order


@router.patch("/api/orders/{id}", status_code=204)
def change_order(id: str, body: JsonOrNone, db: Db) -> None:
    values = order_values(body, update=True)
    if db.execute("SELECT 1 FROM orders WHERE id = ?", (id,)).fetchone() is None:
        raise HTTPException(404, "Unknown order")
    # Update only the fields sent by the client
    update(db, id, values)


@router.delete("/api/orders/{id}", status_code=204)
def delete_order(id: str, db: Db) -> None:
    if db.execute("DELETE FROM orders WHERE id = ?", (id,)).rowcount == 0:
        raise HTTPException(404, "Unknown order")
# endregion
