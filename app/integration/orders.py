"""The orders table as the Work with Records examples read and write it: a row as the client reads it, and the
checked values of a write. Plumbing: app/routes/records_*.py show what the endpoints do.
"""

import math
import re
import sqlite3
from datetime import UTC, date, datetime
from typing import Any

from fastapi import HTTPException

WRITABLE = {"customer": "string", "country": "string", "product": "string", "quantity": "integer", "amount": "number",
            "ordered_on": "date", "status": "string", "priority": "boolean"}
"""The fields a client may write, and their types. "id" is the key: the database assigns it."""

TYPE_NAMES = {"string": "a text", "integer": "a whole number", "number": "a number", "date": "a date (YYYY-MM-DD)",
              "boolean": "true or false"}


def record(row: sqlite3.Row) -> dict[str, Any]:
    """A row as the client reads it: priority is stored as 0 or 1 and read as true or false."""
    return {**dict(row), "priority": bool(row["priority"])}


def order_values(body: Any, update: bool = False) -> dict[str, Any]:
    """The fields of a write, checked: 422 { error } for a body that isn't an object, an unknown field or a value of
    the wrong type. An id in the body is ignored on insert (the database assigns it) and refused on update (it can't
    change). An update needs at least one field: the list sends the changed ones."""
    if not isinstance(body, dict):
        raise HTTPException(422, "Expected an order: a JSON object")
    values: dict[str, Any] = {}
    for field, value in body.items():
        if field == "id":
            if update:
                raise HTTPException(422, "The id can't be changed")
            continue
        if field not in WRITABLE:
            raise HTTPException(422, f"Unknown field: {field}")
        if value is not None and not _is_of_type(WRITABLE[field], value):
            raise HTTPException(422, f"{field} must be {TYPE_NAMES[WRITABLE[field]]} or null")
        values[field] = bool(value) if WRITABLE[field] == "boolean" else value   # a cleared check box is false
    if update and not values:
        raise HTTPException(422, "Expected the changed fields")
    return values


def today() -> str:
    """Today on the server, YYYY-MM-DD (UTC): a new order's default ordered_on."""
    return datetime.now(UTC).date().isoformat()


def insert(db: sqlite3.Connection, values: dict[str, Any]) -> dict[str, Any]:
    """Insert checked values (order_values) and return the stored order, with its id and what the database filled in.
    The column names are WRITABLE's: never the client's."""
    columns = [column for column in values if column in WRITABLE]
    cursor = db.execute(f"INSERT INTO orders ({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))})",
                        [values[column] for column in columns])
    return record(db.execute("SELECT * FROM orders WHERE id = ?", (cursor.lastrowid,)).fetchone())


def update(db: sqlite3.Connection, id: str, values: dict[str, Any]) -> None:
    """Update the checked fields (order_values) of one order."""
    columns = [column for column in values if column in WRITABLE]
    db.execute(f"UPDATE orders SET {', '.join(f'{column} = ?' for column in columns)} WHERE id = ?",
               [*(values[column] for column in columns), id])


def _is_of_type(type: str, value: Any) -> bool:
    match type:
        case "string":
            return isinstance(value, str)
        case "integer":
            return isinstance(value, int) and not isinstance(value, bool)
        case "number":
            return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
        case "date":
            return isinstance(value, str) and _is_date(value)
        case _:
            return isinstance(value, bool)


def _is_date(value: str) -> bool:
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True
