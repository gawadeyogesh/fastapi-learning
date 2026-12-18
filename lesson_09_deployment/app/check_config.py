"""
Validate the configuration BEFORE starting the server.

    python -m app.check_config      # exit 0 = OK, exit 1 = bad config (printed)

Why a separate step? With --workers N, uvicorn's manager process does not load
the app itself; each WORKER does. A worker that crashes on bad config is simply
RESTARTED by the manager -> endless crash loop, the container never exits and
the deployment never "fails". (We found this in Lesson 9 by testing it.)
Running this check first makes the container exit immediately with a clear error.
"""
import sys

from pydantic import ValidationError


def main() -> int:
    from app.core.config import Settings
    try:
        settings = Settings()
    except ValidationError as e:
        print(f"CONFIG ERROR - refusing to start:\n{e}", file=sys.stderr)
        return 1
    print(f"config OK: {settings.app_name} v{settings.app_version} ({settings.environment})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
