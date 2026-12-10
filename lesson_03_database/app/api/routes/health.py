from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db

router = APIRouter(tags=["system"])


@router.get("/health")
def health(settings: Settings = Depends(get_settings)):
    """Liveness: is the process running?"""
    return {"status": "ok", "version": settings.app_version, "environment": settings.environment}


@router.get("/health/db")
def health_db(db: Session = Depends(get_db)):
    """Readiness: can we actually reach the database?"""
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Database unavailable")
    return {"database": "ok"}
