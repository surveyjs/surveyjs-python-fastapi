"""The comments on data-corrupting pitfalls are inside the regions the docs show, the regions hold no plumbing, and
the router modules stand alone."""

import re

from app.demo.code_panel import regions_in
from app.settings import ROOT

PLUMBING = ["sqlite3", "lastrowid", "json.dumps", "ensure_ascii", "httpx2", "TimeoutException", "ConnectError",
            "strftime", "isoformat"]


def region(path: str, id: str) -> str:
    found = regions_in(path).get(id)
    assert found is not None, f"{path} has sjs:{id}"
    return found.code


RAW_BODY = "Decode the raw body so that empty JSON objects stay objects"
DECODE = "JsonBody"   # app/integration/stored_json.py: json.loads of the raw body, not a Pydantic model


def test_the_pitfall_comments_are_inside_the_regions() -> None:
    """The texts are the reference's DisplayedRegionsTest (the meta prompt's "The comments a test checks"), with this
    platform's code for the reference's part."""
    pitfalls = [
        ("app/routes/save_response.py", "save-response.server", [RAW_BODY, DECODE]),
        ("app/routes/load_definition_variables_data.py", "load-definition-variables-data.server",
         ["Return an empty JSON object when there are no saved answers", "else {}"]),
        ("app/routes/resume_progress.py", "resume-progress.server", [RAW_BODY, DECODE]),
        ("app/routes/store_files.py", "store-files.server", ["Use a generated storage key and keep the original filename as metadata"]),
        ("app/routes/store_files.py", "store-files.download",
         ["Use the same status for missing and inaccessible files to conceal their existence", "404", "nosniff", "sandbox"]),
        ("app/routes/relational_storage.py", "relational-storage.server", [RAW_BODY, DECODE]),
        ("app/routes/dashboard.py", "dashboard.server", ["Reuse the stored JSON text when returning answers alone"]),
        ("app/routes/creator_load_save.py", "creator-load-save.server", [RAW_BODY, DECODE]),
        ("app/routes/variable_presets.py", "variable-presets.server", [RAW_BODY, DECODE]),
        ("app/routes/validate_response.py", "validate-response.server",
         [RAW_BODY, DECODE, "An empty JSON object is the validator's success result"]),
        ("app/routes/lint_definition.py", "lint-definition.server", [RAW_BODY, DECODE]),
        ("app/routes/records_query.py", "records-query.server",
         ["Use the order ID to break ties", "Count all matching orders before taking a page"]),
        ("app/integration/filter_tree.py", "records-query.filter",
         ["Include null values in negated comparisons", "Apply trimmed, case-insensitive text equality"]),
        ("app/routes/records_edit.py", "records-edit.server",
         ["Return the saved order so that the matrix can use its assigned ID", "Update only the fields sent by the client"]),
    ]
    for path, id, comments in pitfalls:
        code = region(path, id)
        for comment in comments:
            assert comment in code, f"sjs:{id} lost: {comment}"


def test_the_fastapi_pitfalls_are_in_the_regions() -> None:
    """This platform's own: Option A escapes with Jinja's tojson, and every value of a filter reaches SQL as a "?"."""
    assert "tojson" in region("app/routes/load_definition_variables_data.py", "load-definition-variables-data.server")
    query = region("app/integration/filter_tree.py", "records-query.filter")
    assert "bind(" in query and "ESCAPE '!'" in query


def test_server_regions_show_no_plumbing() -> None:
    for path in [*sorted((ROOT / "app" / "routes").glob("*.py")), ROOT / "app" / "integration" / "filter_tree.py"]:
        for id, found in regions_in(path.relative_to(ROOT).as_posix()).items():
            for token in PLUMBING:
                assert token not in found.code, f"sjs:{id} shows {token}"
            assert "app.state" not in found.code, f"sjs:{id} reaches into app.state: use a dependency"


def test_router_modules_stand_alone() -> None:
    for path in sorted((ROOT / "app" / "routes").glob("*.py")):
        source = path.read_text(encoding="utf-8")
        assert not re.search(r"^from app\.routes|^import app\.routes|^from \. ", source, re.M), f"{path.name} imports a router"
        assert "os.environ" not in source and "getenv" not in source, f"{path.name} reads the environment"
        if path.name != "__init__.py":
            assert source.startswith('"""'), f"{path.name} starts with what it serves"
            assert "router = APIRouter()" in source, path.name


def test_no_module_reads_the_environment_but_settings() -> None:
    for path in sorted((ROOT / "app").rglob("*.py")):
        if path.name != "settings.py":
            assert "os.environ" not in path.read_text(encoding="utf-8"), path
