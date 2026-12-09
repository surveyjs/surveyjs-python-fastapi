"""Filter, Sort, and Paginate on the Server: POST /api/orders/query answers one page and the total, POST
/api/orders/count the total alone. The list sends its filter as a tree (toFilterTree), never as an expression."""

from typing import Any

from fastapi import APIRouter

from app.db import Db
from app.integration.filter_tree import Field, order_by, where
from app.integration.orders import record
from app.integration.read_request import ReadRequest, filter_from
from app.integration.stored_json import JsonOrNone

router = APIRouter()


# region sjs:records-query.server
# Map allowed filter and sort fields to database columns and types
ORDER_FIELDS: dict[str, Field] = {
    "id": ("id", "number"), "customer": ("customer", "string"), "country": ("country", "string"),
    "product": ("product", "string"), "quantity": ("quantity", "number"), "amount": ("amount", "number"),
    "ordered_on": ("ordered_on", "date"), "status": ("status", "string"), "priority": ("priority", "boolean"),
}


# Accept the filter tree in the POST body for a read-only query
@router.post("/api/orders/query")
def query_orders(body: JsonOrNone, db: Db) -> dict[str, Any]:
    # Use the order ID to break ties so that the order stays consistent across pages
    read = ReadRequest.parse(body, ORDER_FIELDS, key="id")
    condition, params = where(read.filter, ORDER_FIELDS)
    # Count all matching orders before taking a page
    total = db.execute(f"SELECT COUNT(*) FROM orders WHERE {condition}", params).fetchone()[0]
    sort = ", ".join(order_by(ORDER_FIELDS[field], direction) for field, direction in read.sort)
    rows = db.execute(f"SELECT * FROM orders WHERE {condition} ORDER BY {sort} LIMIT ? OFFSET ?",
                      [*params, read.take, read.skip])
    return {"records": [record(row) for row in rows], "total": total}
# endregion


# POST /api/orders/count — { filter } → { total }: the Filter Control's "Show N items", without reading the records
@router.post("/api/orders/count")
def count_orders(body: JsonOrNone, db: Db) -> dict[str, int]:
    condition, params = where(filter_from(body), ORDER_FIELDS)   # 400 { error } unless the body fits
    return {"total": db.execute(f"SELECT COUNT(*) FROM orders WHERE {condition}", params).fetchone()[0]}
