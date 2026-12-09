"""Work with Records: GET /api/orders, POST /api/orders/query and /count, the writes of records-edit, and (demo only)
X-Demo-Fail, Start over and a visitor's own copy of the orders. The reference's RecordsTest and RecordsSandboxTest."""

import json
import sqlite3
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from app.seed import seed_orders
from app.settings import ROOT
from tests.conftest import Api, start_app

READ = {"skip": 0, "take": 10, "filter": None, "sort": []}
SEEDED: list[dict[str, Any]] = json.loads((ROOT / "shared/seed/orders.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def seeded_orders(api: Api) -> Iterator[None]:
    """Every test starts from the seeded orders, and the next new id is 241 again."""
    with api.db() as db:
        seed_orders(db)
        db.execute("UPDATE sqlite_sequence SET seq = 240 WHERE name = 'orders'")
    yield


def orders(api: Api) -> list[dict[str, Any]]:
    return api.get("/api/orders").json()


def by_id(api: Api, id: int) -> dict[str, Any] | None:
    return next((order for order in orders(api) if order["id"] == id), None)


def error(response: Any, status: int, text: str) -> None:
    assert (response.status_code, response.json()) == (status, {"error": text})


# records-load

def test_get_returns_every_order_in_key_order_as_seeded(api: Api) -> None:
    response = api.get("/api/orders")
    assert response.status_code == 200
    assert response.json() == SEEDED   # the same values: priority is true or false
    assert len(response.json()) == 240


# records-query

def test_query_returns_one_page_and_the_total(api: Api) -> None:
    page = api.post("/api/orders/query", json={**READ, "skip": 10}).json()
    assert page["total"] == 240
    assert [order["id"] for order in page["records"]] == list(range(11, 21))
    assert page["records"][0] == SEEDED[10]


def test_query_filters_with_a_tree_and_sorts_with_the_key_last(api: Api) -> None:
    tree = {"and": [{"field": "country", "op": "equal", "value": "germany"}, {"field": "priority", "op": "equal", "value": True}]}
    page = api.post("/api/orders/query", json={**READ, "take": 100, "filter": tree,
                                               "sort": [{"field": "amount", "direction": "desc"}]}).json()
    expected = [o["id"] for o in sorted((o for o in SEEDED if o["country"] == "Germany" and o["priority"]),
                                        key=lambda o: (-o["amount"], o["id"]))]
    assert expected
    assert [order["id"] for order in page["records"]] == expected
    assert page["total"] == len(expected)


def test_a_quote_in_a_value_is_a_value(api: Api) -> None:
    page = api.post("/api/orders/query", json={**READ, "take": 100,
                                               "filter": {"field": "customer", "op": "contains", "value": "O'Brien"}}).json()
    expected = sum(1 for o in SEEDED if o["customer"] == "Liam O'Brien")
    assert expected > 0
    assert page["total"] == expected
    assert {order["customer"] for order in page["records"]} == {"Liam O'Brien"}


def query_ids(api: Api, tree: Any, sort: list[dict[str, Any]] | None = None) -> list[int]:
    page = api.post("/api/orders/query", json={**READ, "take": 100, "filter": tree, "sort": sort or []}).json()
    assert page["total"] <= 100
    return [order["id"] for order in page["records"]]


def test_a_value_is_coerced_to_its_fields_type(api: Api) -> None:
    eleven = query_ids(api, {"field": "quantity", "op": "equal", "value": 11})
    assert eleven and query_ids(api, {"field": "quantity", "op": "equal", "value": " 11 "}) == eleven
    urgent = [o["id"] for o in SEEDED if o["priority"]]
    assert urgent and query_ids(api, {"field": "priority", "op": "equal", "value": "TRUE"}) == urgent
    error(api.post("/api/orders/query", json={**READ, "filter": {"field": "priority", "op": "equal", "value": "yes"}}), 400, FILTER)
    error(api.post("/api/orders/query", json={**READ, "filter": {"field": "ordered_on", "op": "less", "value": "2026-02-30"}}), 400, FILTER)


def test_percent_and_underscore_are_taken_literally(api: Api) -> None:
    for text in ("100%", "_"):
        expected = [o["id"] for o in SEEDED if o["product"] and text in o["product"].lower()]
        assert expected, text
        assert query_ids(api, {"field": "product", "op": "contains", "value": text}) == expected


def test_text_compares_trimmed_and_in_lower_case(api: Api) -> None:
    expected = [o["id"] for o in SEEDED if (o["country"] or "").strip().lower() == "germany"]
    assert query_ids(api, {"field": "country", "op": "equal", "value": "  GERMANY "}) == expected


def test_empty_values_sort_last_in_both_directions(api: Api) -> None:
    empty = {o["id"] for o in SEEDED if not o["status"]}
    assert empty
    for direction in ("asc", "desc"):
        page = api.post("/api/orders/query", json={**READ, "skip": 240 - len(empty), "take": 100,
                                                   "sort": [{"field": "status", "direction": direction}]}).json()
        assert {order["id"] for order in page["records"]} == empty, direction


def test_count_returns_the_total_a_filter_matches(api: Api) -> None:
    expected = sum(1 for o in SEEDED if o["status"] is None)
    assert api.post("/api/orders/count", json={"filter": {"field": "status", "op": "empty"}}).json() == {"total": expected}
    assert api.post("/api/orders/count", json={"filter": None}).json() == {"total": 240}


SHAPE = "Expected { skip, take, filter, sort }"
RANGE = "skip must be 0 or more and take 1 to 100"
FILTER = "The filter is not valid"


@pytest.mark.parametrize(("body", "text"), [
    pytest.param([1, 2], SHAPE, id="not an object"),
    pytest.param({"skip": 0, "take": 10, "filter": None}, SHAPE, id="a missing key"),
    pytest.param({**READ, "search": "x"}, SHAPE, id="an extra key"),
    pytest.param({**READ, "sort": "amount"}, SHAPE, id="sort is not a list"),
    pytest.param({**READ, "sort": [{"direction": "asc"}]}, SHAPE, id="a sort item without a field"),
    pytest.param({**READ, "sort": [{"field": "amount", "direction": "up"}]}, SHAPE, id="a sort direction"),
    pytest.param({**READ, "skip": -1}, RANGE, id="skip below 0"),
    pytest.param({**READ, "take": 0}, RANGE, id="take 0"),
    pytest.param({**READ, "take": 101}, RANGE, id="take over 100"),
    pytest.param({**READ, "take": "10"}, RANGE, id="take as text"),
    pytest.param({**READ, "take": True}, RANGE, id="take as a boolean"),
    pytest.param({**READ, "filter": {"field": "amount", "op": "like", "value": 1}}, FILTER, id="an unknown operator"),
    pytest.param({**READ, "filter": "{amount} > 1"}, FILTER, id="expression text"),
    pytest.param({**READ, "filter": {"field": "amount", "op": "greater", "value": "a lot"}}, FILTER, id="a value of the wrong type"),
    pytest.param({**READ, "filter": {"and": [{"const": True}]}}, FILTER, id="a group of one"),
    pytest.param({**READ, "filter": {"field": "secret", "op": "equal", "value": 1}}, "Unknown field: secret", id="an unknown filter field"),
    pytest.param({**READ, "sort": [{"field": "secret"}]}, "Unknown field: secret", id="an unknown sort field"),
])
def test_query_refuses_a_body_it_does_not_expect(api: Api, body: Any, text: str) -> None:
    error(api.post("/api/orders/query", json=body), 400, text)


def test_a_body_that_is_not_json_gets_the_endpoints_own_error(api: Api) -> None:
    """As the reference's json_decode: not the app's usual "The request body is not valid JSON"."""
    text = {"content": b"skip=0", "headers": {"Content-Type": "application/json"}}
    error(api.post("/api/orders/query", **text), 400, SHAPE)
    error(api.post("/api/orders/count", **text), 400, "Expected { filter }")
    error(api.post("/api/orders", **text), 422, "Expected an order: a JSON object")
    error(api.request("PATCH", "/api/orders/1", **text), 422, "Expected an order: a JSON object")
    assert orders(api) == SEEDED


def test_a_missing_or_null_direction_sorts_ascending(api: Api) -> None:
    for item in ({"field": "amount"}, {"field": "amount", "direction": None}):
        page = api.post("/api/orders/query", json={**READ, "sort": [item]}).json()
        amounts = [order["amount"] for order in page["records"]]
        assert amounts == sorted(amounts)


def test_count_refuses_a_body_it_does_not_expect(api: Api) -> None:
    error(api.post("/api/orders/count", json=READ), 400, "Expected { filter }")
    error(api.post("/api/orders/count", json={"filter": {"field": "secret", "op": "empty"}}), 400, "Unknown field: secret")
    error(api.post("/api/orders/count", json={"filter": {"nope": []}}), 400, FILTER)


# records-edit

def test_insert_then_update_round_trip(api: Api) -> None:
    response = api.post("/api/orders", json={"id": 7, "customer": "Zoë Laurent", "amount": 12.5})
    assert response.status_code == 201
    stored = response.json()
    assert stored == {"id": 241, "customer": "Zoë Laurent", "country": None, "product": None, "quantity": None,
                      "amount": 12.5, "ordered_on": datetime.now(UTC).date().isoformat(), "status": "new",
                      "priority": False}   # the id in the body is ignored: the database assigns it

    assert api.request("PATCH", "/api/orders/241", json={"quantity": 3, "priority": True}).status_code == 204

    assert by_id(api, 241) == {**stored, "quantity": 3, "priority": True}
    assert by_id(api, 7) == SEEDED[6]   # order 7 didn't change


def test_update_changes_only_the_fields_it_receives(api: Api) -> None:
    assert api.request("PATCH", "/api/orders/1", json={"status": None}).status_code == 204
    assert by_id(api, 1) == {**SEEDED[0], "status": None}


def test_delete_removes_one_order(api: Api) -> None:
    assert api.delete("/api/orders/5").status_code == 204
    assert api.count("orders") == 239
    assert by_id(api, 5) is None


def test_an_unknown_order_is_404(api: Api) -> None:
    error(api.request("PATCH", "/api/orders/999", json={"quantity": 1}), 404, "Unknown order")
    error(api.delete("/api/orders/999"), 404, "Unknown order")
    error(api.delete("/api/orders/abc"), 404, "Unknown order")


@pytest.mark.parametrize(("method", "url", "body", "text"), [
    pytest.param("POST", "/api/orders", [1, 2], "Expected an order: a JSON object", id="insert: not an object"),
    pytest.param("POST", "/api/orders", {"discount": 5}, "Unknown field: discount", id="insert: an unknown field"),
    pytest.param("POST", "/api/orders", {"quantity": "3"}, "quantity must be a whole number or null", id="insert: a number as text"),
    pytest.param("POST", "/api/orders", {"quantity": 1.5}, "quantity must be a whole number or null", id="insert: a fraction for a whole number"),
    pytest.param("POST", "/api/orders", {"quantity": True}, "quantity must be a whole number or null", id="insert: a boolean as a whole number"),
    pytest.param("POST", "/api/orders", {"amount": "ten"}, "amount must be a number or null", id="insert: a text as a number"),
    pytest.param("POST", "/api/orders", {"ordered_on": "02.12.2026"}, "ordered_on must be a date (YYYY-MM-DD) or null", id="insert: a date"),
    pytest.param("POST", "/api/orders", {"ordered_on": "2026-02-30"}, "ordered_on must be a date (YYYY-MM-DD) or null", id="insert: no such day"),
    pytest.param("POST", "/api/orders", {"priority": "yes"}, "priority must be true or false or null", id="insert: a boolean"),
    pytest.param("POST", "/api/orders", {"customer": {"first": "Ann"}}, "customer must be a text or null", id="insert: a text"),
    pytest.param("PATCH", "/api/orders/1", {"id": 2, "quantity": 1}, "The id can't be changed", id="update: an id in the body"),
    pytest.param("PATCH", "/api/orders/1", {}, "Expected the changed fields", id="update: no fields"),
    pytest.param("PATCH", "/api/orders/1", {"discount": 5}, "Unknown field: discount", id="update: an unknown field"),
    pytest.param("PATCH", "/api/orders/1", {"amount": "12"}, "amount must be a number or null", id="update: a wrong type"),
])
def test_a_write_with_an_unknown_field_or_a_wrong_type_is_422(api: Api, method: str, url: str, body: Any, text: str) -> None:
    error(api.request(method, url, json=body), 422, text)
    assert orders(api) == SEEDED   # nothing changed


# Demo only

def test_the_demo_fails_a_write_on_request_and_never_a_read(api: Api) -> None:
    fail = {"X-Demo-Fail": "1"}
    error(api.request("PATCH", "/api/orders/1", json={"quantity": 1}, headers=fail), 503, "The demo failed this write on purpose")
    assert api.post("/api/orders", json={}, headers=fail).status_code == 503
    assert api.delete("/api/orders/1", headers=fail).status_code == 503
    assert api.get("/api/orders", headers=fail).status_code == 200
    assert api.post("/api/orders/query", json=READ, headers=fail).status_code == 200
    assert api.post("/api/orders/count", json={"filter": None}, headers=fail).status_code == 200
    assert orders(api) == SEEDED


def test_start_over_restores_the_seeded_orders(api: Api) -> None:
    assert api.request("PATCH", "/api/orders/1", json={"quantity": 99}).status_code == 204
    assert api.delete("/api/orders/2").status_code == 204
    assert api.post("/api/orders", json={}).status_code == 201

    assert api.post("/demo/orders/reset", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert by_id(api, 1)["quantity"] == 99
    reset = api.post("/demo/orders/reset", headers={"Sec-Fetch-Site": "same-origin"})
    assert (reset.status_code, reset.content) == (204, b"")

    assert orders(api) == SEEDED
    assert api.post("/api/orders", json={}).json()["id"] == 242   # AUTOINCREMENT: an id is never used twice, even after a reset


def test_the_data_panel_shows_the_row_count_and_what_changed(api: Api) -> None:
    assert api.get("/demo/stored/records-load").json() == {"orders": "240 rows"}
    assert api.get("/demo/stored/records-query").json() == {"orders": "240 rows"}
    api.request("PATCH", "/api/orders/1", json={"quantity": 99, "status": "new"})
    api.delete("/api/orders/2")
    added = api.post("/api/orders", json={"customer": "Ann"}).json()
    assert api.get("/demo/stored/records-edit").json() == {
        "orders": "240 rows",
        "added": [added],
        "changed": [{"changed": ["quantity", "status"], **by_id(api, 1)}],
        "removed": [2],
    }


def test_one_visitors_writes_do_not_show_for_another(tmp_path: Path) -> None:
    """RecordsSandboxTest: on the demo each visitor writes to their own copy of the seeded database."""
    with start_app(tmp_path, demo_mode=True) as ann, start_app(tmp_path, demo_mode=True) as ben:
        assert ann.request("PATCH", "/api/orders/1", json={"quantity": 99}).status_code == 204
        assert ann.delete("/api/orders/2").status_code == 204
        assert ann.post("/api/orders", json={"customer": "Ann"}).status_code == 201

        ann_orders, ben_orders = orders(ann), orders(ben)
        assert ann.sid != ben.sid
        assert [by_id(ann, 1)["quantity"], by_id(ann, 2), ann_orders[-1]["id"]] == [99, None, 241]
        assert ben_orders == SEEDED
        assert ann.count("orders") == 240   # the seeded database itself doesn't change


def test_a_sandbox_made_before_the_orders_table_is_replaced(tmp_path: Path) -> None:
    """A copy from before a deploy that added a table (orders) starts over from the seed, as the reference's Sandbox
    does; a current copy keeps its writes."""
    with start_app(tmp_path, demo_mode=True) as visitor:
        assert visitor.request("PATCH", "/api/orders/1", json={"quantity": 99}).status_code == 204
        sandbox = visitor.settings.sandbox_dir / f"{visitor.sid}.sqlite"
        assert by_id(visitor, 1)["quantity"] == 99   # a current copy keeps its writes

        old = sqlite3.connect(sandbox, autocommit=True)
        try:
            old.execute("DROP TABLE orders")
            old.execute("INSERT INTO customers (email) VALUES ('kept@example.com')")
        finally:
            old.close()

        assert orders(visitor) == SEEDED
        assert "kept@example.com" not in visitor.get("/demo/stored/async-functions").json()["customers"]
