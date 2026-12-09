"""Demo only: the two controls records-edit adds around its list. Delete this file (and its lines in app/main.py)
when you copy an example into your app."""

from fastapi import APIRouter, HTTPException, Request, Response

from app.db import Db
from app.seed import seed_orders

router = APIRouter()


async def demo_fail_write(request: Request) -> None:
    """records-edit's "Fail the next write" sends its next write with X-Demo-Fail, and this answers it with 503 before
    the route runs, so the page can show what a failed write does. Nothing is written. app/main.py adds it to
    records_edit's router only: POST /api/orders, PATCH and DELETE /api/orders/{id}, never a read."""
    if "x-demo-fail" in request.headers:
        raise HTTPException(503, "The demo failed this write on purpose")


@router.post("/demo/orders/reset", status_code=204)
def reset_orders(request: Request, db: Db) -> Response:
    """records-edit's Start over: the seeded orders again (in demo mode, in the visitor's sandbox). Same-origin only:
    the page's fetch sends Sec-Fetch-Site: same-origin, a cross-site form post doesn't."""
    if request.headers.get("sec-fetch-site") != "same-origin":
        raise HTTPException(403, "Start over works from this site's page only")
    seed_orders(db)
    return Response(status_code=204)
