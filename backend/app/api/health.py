from __future__ import annotations

from fastapi import APIRouter, Request, Response
from sqlalchemy import text

from app import __version__

router = APIRouter(tags=["health"])


@router.get("/health")
def health(request: Request, response: Response) -> dict[str, str]:
    """Liveness plus a database round-trip. 503 if the database is unreachable."""
    db = "ok"
    try:
        with request.app.state.engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        db = "unavailable"
        response.status_code = 503
    return {"status": "ok" if db == "ok" else "degraded", "database": db, "version": __version__}
