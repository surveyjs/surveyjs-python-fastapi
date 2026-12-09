"""Load All Records into the Client: GET /api/orders, every order for the list to filter, sort and page in the
browser. records-edit reads with it too."""

from typing import Any

from fastapi import APIRouter

from app.db import Db
from app.integration.orders import record

router = APIRouter()


# region sjs:records-load.server
# Return the full dataset for client-side filtering, sorting, and pagination
@router.get("/api/orders")
def load_orders(db: Db) -> list[dict[str, Any]]:
    return [record(row) for row in db.execute("SELECT * FROM orders ORDER BY id")]
# endregion
