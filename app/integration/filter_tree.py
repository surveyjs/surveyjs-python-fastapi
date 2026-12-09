"""A filter tree, toFilterTree(request.filter) in the browser, as an SQL condition with its parameters. The tree's
shape is survey-core's filter-tree.schema.json, and its meaning is the list's own filter, as survey-core/query
renders it for a Node server:
- each condition is two-valued: a null field is never equal, greater or containing, and always "not" it;
- text compares trimmed and case-insensitively, and contains is a substring with % and _ taken literally;
- a value is coerced to its field's type ('10' is 10 for a number field).

`fields` is the allowlist, code and never request data: field name -> (column, type), where type is "string",
"number", "date" (a "YYYY-MM-DD" text) or "boolean". Column names come from it only, and every value of the tree
reaches SQL as a "?" parameter. Used by records-query; when you copy it, copy this file too.
"""

import json
import math
import re
from dataclasses import dataclass
from datetime import date
from typing import Any

from fastapi import HTTPException

Field = tuple[str, str]
"""(column, type) of an allowed field"""

OPERATORS = {"equal": "scalar", "notequal": "scalar", "greater": "scalar", "less": "scalar",
             "greaterorequal": "scalar", "lessorequal": "scalar", "contains": "scalar", "notcontains": "scalar",
             "anyof": "list", "noneof": "list", "allof": "list", "empty": "none", "notempty": "none"}


@dataclass(frozen=True)
class Condition:
    """One condition after the field lookup and the coercion to the field's type."""

    column: str
    type: str
    op: str
    value: Any


# region sjs:records-query.filter
# Translate the validated filter tree into an SQL condition with bound parameters
def where(tree: dict[str, Any] | None, fields: dict[str, Field]) -> tuple[str, list[Any]]:
    params: list[Any] = []
    return ("1 = 1" if tree is None else _node(tree, fields, params)), params


def _node(node: dict[str, Any], fields: dict[str, Field], params: list[Any]) -> str:
    match next(iter(node)):
        case "and" | "or" as kind:
            return "(" + f" {kind.upper()} ".join(_node(item, fields, params) for item in node[kind]) + ")"
        case "not":
            return f"NOT {_node(node['not'], fields, params)}"
        case "const":
            return "1 = 1" if node["const"] else "1 = 0"
    return _condition(_prepare(node, fields), params)


def _condition(c: Condition | bool, params: list[Any]) -> str:
    if isinstance(c, bool):
        return "1 = 1" if c else "1 = 0"
    column, op, value = f'"{c.column}"', c.op, c.value

    def bind(v: Any) -> str:
        params.append(v)
        return "?"

    is_ = lambda test: f"({column} IS NOT NULL AND {test})"
    # Include null values in negated comparisons to match filtering in the browser
    is_not = lambda test: f"({column} IS NULL OR NOT {test})"
    compared = f"LOWER(TRIM({column}))" if c.type == "string" else column
    compared_value = lambda v: v.strip().lower() if c.type == "string" else v
    equal = lambda v: f"({compared} = {bind(compared_value(v))})"
    in_ = lambda: f"({compared} IN ({', '.join(bind(compared_value(v)) for v in value)}))"
    text = f"LOWER({column})" if c.type == "string" else f"LOWER(CAST({column} AS TEXT))"
    like = lambda t: f"({text} LIKE {bind(_like_pattern(t))} ESCAPE '!')"

    match op:
        case "equal": return is_(equal(value))
        case "notequal": return is_not(equal(value))
        case "greater": return is_(f"({column} > {bind(value)})")
        case "less": return is_(f"({column} < {bind(value)})")
        # Apply trimmed, case-insensitive text equality in inclusive comparisons
        case "greaterorequal": return is_(f"({equal(value)} OR {column} > {bind(value)})")
        case "lessorequal": return is_(f"({equal(value)} OR {column} < {bind(value)})")
        case "contains": return is_(like(value))
        case "notcontains": return is_not(like(value))
        case "allof": return is_("(" + " AND ".join(like(t) for t in value) + ")")
        case "anyof": return is_(in_())
        case "noneof": return is_not(in_())
        case "empty": return f"({column} IS NULL" + (f" OR {column} = ''" if c.type == "string" else "") + ")"
        case _: return f"({column} IS NOT NULL" + (f" AND {column} <> ''" if c.type == "string" else "") + ")"
# endregion


def is_valid(node: Any) -> bool:
    """True when node has the shape filter-tree.schema.json describes."""
    if not isinstance(node, dict) or not node:
        return False
    for kind in ("and", "or"):
        if kind in node:
            items = node[kind]
            return list(node) == [kind] and isinstance(items, list) and len(items) >= 2 and all(is_valid(i) for i in items)
    if "not" in node:
        return list(node) == ["not"] and is_valid(node["not"])
    if "const" in node:
        return list(node) == ["const"] and isinstance(node["const"], bool)
    if set(node) - {"field", "op", "value"} or not isinstance(node.get("field"), str) or node["field"] == "" \
            or not isinstance(node.get("op"), str) or node["op"] not in OPERATORS:
        return False
    match OPERATORS[node["op"]]:
        case "none":
            return "value" not in node
        case "scalar":
            return "value" in node and _is_scalar(node["value"])
        case _:
            value = node.get("value")
            return isinstance(value, list) and value != [] and all(_is_scalar(v) for v in value)


def order_by(field: Field, direction: str) -> str:
    """The read request's sort, as the list sorts on its own: empty values last in both directions, and text by its
    lower case. field is the allowlist's (column, type)."""
    column, type = f'"{field[0]}"', field[1]
    way = "DESC" if direction == "desc" else "ASC"
    if type == "string":
        return f"({column} IS NULL OR {column} = ''), LOWER({column}) {way}"
    return f"{column} IS NULL, {column} {way}"


def _prepare(node: dict[str, Any], fields: dict[str, Field]) -> Condition | bool:
    """One condition after the field lookup and the coercion to the field's type, or True / False where the list
    answers the same for every value ("contains ''" is False), as survey-core/query folds them. "= ''" is "empty",
    as toFilterTree writes it."""
    if node["field"] not in fields:
        raise HTTPException(400, f"Unknown field: {node['field']}")
    column, type = fields[node["field"]]
    op, value = node["op"], node.get("value")
    c = lambda op, value: Condition(column, type, op, value)

    match op:
        case "empty" | "notempty":
            return c(op, None)
        case "equal" | "notequal" if value == "":
            return c("empty" if op == "equal" else "notempty", None)
        case "contains" | "notcontains":
            # the list: contains of "" or a falsy value is false for every record, and so is notcontains ""
            if value == "" or (op == "contains" and not value):
                return False
            return c(op, _as_text(value))
        case "allof":
            # on a text: every item is a substring; a falsy item matches nothing
            if any(not item for item in value):
                return False
            return c(op, [_as_text(item) for item in value])
        case "anyof" | "noneof":
            return c(op, [_coerce(type, item) for item in value])
    return c(op, _coerce(type, value))


_NUMBER = re.compile(r"[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?")
_DATE = re.compile(r"(\d{4})-(\d{2})-(\d{2})(T([01]\d|2[0-3]):[0-5]\d(:[0-5]\d(\.\d{1,3})?)?(Z|[+-]([01]\d|2[0-3]):[0-5]\d))?")


def _coerce(type: str, value: Any) -> Any:
    """A value of the tree as its field's type: the tree keeps what the expression typed ('10' is a text)."""
    match type:
        case "number" if isinstance(value, (int, float)) and not isinstance(value, bool):
            return value
        case "number" if isinstance(value, str) and _NUMBER.fullmatch(value.strip()):
            return int(value) if re.fullmatch(r"\s*[+-]?\d+\s*", value) else float(value)
        case "boolean" if isinstance(value, bool):
            return value
        case "boolean" if isinstance(value, str) and value.lower() in ("true", "false"):
            return value.lower() == "true"
        case "date" if isinstance(value, str) and _is_date(value):
            return value
        case "string":
            return _as_text(value)
    raise HTTPException(400, "The filter is not valid")


def _like_pattern(text: str) -> str:
    """'%<text>%' in lower case, with LIKE's own characters escaped by "!" (ESCAPE '!')."""
    return "%" + text.lower().replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%"


def _as_text(value: Any) -> str:
    """A scalar as JavaScript's String() writes it, which is what the list compares a text with."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() and abs(value) < 1e15 else json.dumps(value)
    return str(value)


def _is_scalar(value: Any) -> bool:
    return isinstance(value, (str, bool, int)) or (isinstance(value, float) and math.isfinite(value))


def _is_date(value: str) -> bool:
    """"YYYY-MM-DD" for a calendar date, or ISO 8601 with an offset for a moment, as toFilterTree writes dates."""
    if not (m := _DATE.fullmatch(value)):
        return False
    try:
        date(int(m[1]), int(m[2]), int(m[3]))
    except ValueError:
        return False
    return True
