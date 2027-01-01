"""Local-only server with Uvicorn's built-in Python file reloader."""
from pathlib import Path
import sys

import uvicorn

BACKEND = Path(__file__).resolve().parent


def demo_app():
    from offercheck.api import create_app
    return create_app(live=False, contextual=True)


def main():
    if len(sys.argv) != 1:
        sys.exit("Development mode is local-only and accepts no flags.")
    # Isolated Python omits the script directory. Add only the backend for
    # Uvicorn's import-by-name worker, including after a reload.
    sys.path.insert(0, str(BACKEND))
    print("OfferCheck local-only: http://127.0.0.1:8000/  (Ctrl+C to stop)", flush=True)
    uvicorn.run("dev:demo_app", factory=True, host="127.0.0.1", port=8000,
                reload=True, reload_dirs=[str(BACKEND)], workers=1,
                access_log=False, proxy_headers=False, log_level="critical")


if __name__ == "__main__":
    main()
