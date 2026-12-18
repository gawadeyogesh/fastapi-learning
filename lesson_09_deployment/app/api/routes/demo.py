"""
DEMO ONLY (not mounted in production): see with your own eyes how
def / async def / blocking-inside-async behave under concurrent load.

Each endpoint "waits" 0.5 s. Fire 5 requests AT THE SAME TIME
(run:  python scripts/concurrency_demo.py  while the server is running):
  /demo/async-sleep  -> all 5 finish in ~0.5 s   (event loop switches while waiting)
  /demo/sync-sleep   -> all 5 finish in ~0.5 s   (FastAPI runs `def` in a thread pool)
  /demo/blocking-bad -> takes ~2.5 s !!!         (time.sleep blocks THE event loop)
"""
import asyncio
import time

from fastapi import APIRouter

router = APIRouter(prefix="/demo", tags=["demo"])

DELAY = 0.5


@router.get("/async-sleep")
async def async_sleep():
    await asyncio.sleep(DELAY)        # non-blocking wait  ✅
    return {"kind": "async def + await"}


@router.get("/sync-sleep")
def sync_sleep():
    time.sleep(DELAY)                 # blocking, but runs in a worker thread  ✅
    return {"kind": "def (thread pool)"}


@router.get("/crash")
async def crash():
    """Lesson 7: simulate a BUG. Check the response (generic 500) and the server log (full stack trace)."""
    raise RuntimeError("DB connection failed: postgres://admin:SuperSecret@10.0.0.5")


@router.get("/blocking-bad")
async def blocking_bad():
    time.sleep(DELAY)                 # ❌ blocks the WHOLE event loop - NEVER do this
    return {"kind": "async def + blocking call (BAD)"}
