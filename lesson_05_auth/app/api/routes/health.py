from fastapi import APIRouter, HTTPException, status
from sqlalchemy import text

from app.api.deps import SessionDep, SettingsDep

router = APIRouter(tags=["system"])


@router.get("/health")
def health(settings: SettingsDep):
    """Liveness: is the process running?"""
    return {"status": "ok", "version": settings.app_version, "environment": settings.environment}


@router.get("/health/db")
def health_db(db: SessionDep):
    """Readiness: can we actually reach the database?"""
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Database unavailable")
    return {"database": "ok"}
