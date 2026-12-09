"""POST /api/orders/query returns the records survey-core's own list returns when it filters and sorts the same
orders itself: shared/seed/records-parity.json, written by shared/seed/records-parity.mjs. The reference's
RecordsQueryParityTest."""

import json
from typing import Any

import pytest

from app.settings import ROOT
from tests.conftest import Api

CASES: list[dict[str, Any]] = json.loads((ROOT / "shared/seed/records-parity.json").read_text(encoding="utf-8"))["cases"]

DIFFERENCES = {
    "anyof and not anyof": ("order", "Sorted by customer: SQLite compares code points, so names that start with Á, Å, É or Ø"
                            " sort after Z. The list sorts with localeCompare(), which puts them among A, E and O."),
    "sort text with _ and -": ("order", "SQLite sorts '-' (U+002D) before '_' (U+005F). The list's localeCompare() puts '_'"
                               " first: 'USB_C hub' before 'USB-C cable'."),
    "sort non-ASCII names": ("order", "SQLite compares code points, so names that start with Á, Å, É or Ø sort after Z. The"
                             " list sorts with localeCompare(), which puts them among A, E and O."),
}
"""The cases SQLite can't answer as the list does: (what differs, why). Each still runs. "order": the same records in
another order. "records": other records. A case that starts to match fails, so it leaves this list. The reference
also lists "contains non-ASCII, lower case": app/db.py's Unicode lower() makes it match here."""


@pytest.mark.parametrize("case", CASES, ids=[case["name"] for case in CASES])
def test_the_server_filters_and_sorts_as_the_list_does(api: Api, case: dict[str, Any]) -> None:
    ids: list[int] = []
    total = None
    skip = 0
    while total is None or skip < total:
        response = api.post("/api/orders/query", json={"skip": skip, "take": 100, "filter": case["filter"], "sort": case["sort"]})
        assert response.status_code == 200, f"{case['name']}: {response.text}"
        total = response.json()["total"]
        ids += [order["id"] for order in response.json()["records"]]
        skip += 100

    if case["name"] in DIFFERENCES:
        kind, why = DIFFERENCES[case["name"]]
        assert ids != case["ids"], f"{case['name']} matches the list now: remove it from DIFFERENCES"
        if kind == "order":
            assert sorted(ids) == sorted(case["ids"]), f"{case['name']}: the same records in another order"
        pytest.xfail(why)
    assert total == len(case["ids"]), f"{case['name']}: total"
    assert ids == case["ids"], f"{case['name']}: {case['expression']}"


def test_every_case_in_differences_is_in_the_fixture() -> None:
    names = {case["name"] for case in CASES}
    assert set(DIFFERENCES) <= names
