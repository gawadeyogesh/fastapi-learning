from fastapi import APIRouter, HTTPException, status
from sqlalchemy import text

from app.api.deps import SessionDep, SettingsDep

router = APIRouter(tags=["system"])


@router.get("/health")
async def health(settings: SettingsDep):
    return {"status": "ok", "version": settings.app_version, "environment": settings.environment}


@router.get("/health/db")
async def health_db(db: SessionDep):
    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Database unavailable")
    return {"database": "ok"}
