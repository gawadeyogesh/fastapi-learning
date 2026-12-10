"""
Fire 5 requests AT THE SAME TIME at each demo endpoint and time them.

1. Start the server in one terminal:   fastapi dev app/main.py
2. Run this in another terminal:       python scripts/concurrency_demo.py
"""
import asyncio
import time

import httpx

BASE = "http://127.0.0.1:8000/api/v1/demo"
N = 5


async def hit(client: httpx.AsyncClient, path: str) -> float:
    start = time.perf_counter()
    await asyncio.gather(*(client.get(f"{BASE}/{path}") for _ in range(N)))
    return time.perf_counter() - start


async def main() -> None:
    async with httpx.AsyncClient(timeout=30) as client:
        for path in ("async-sleep", "sync-sleep", "blocking-bad"):
            took = await hit(client, path)
            print(f"{N} concurrent requests to /{path:<13} took {took:.2f} s")


if __name__ == "__main__":
    asyncio.run(main())
