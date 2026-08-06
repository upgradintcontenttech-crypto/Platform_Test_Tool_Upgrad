"""Container health probe. Used by the Dockerfile HEALTHCHECK for local runs.

Render performs its own check against `healthCheckPath` in render.yaml, so this
matters only when running the image directly.
"""

import os
import sys
import urllib.request

port = os.environ.get("PORT", "8000")

try:
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=4) as response:
        sys.exit(0 if response.status == 200 else 1)
except Exception:  # noqa: BLE001 - any failure means unhealthy
    sys.exit(1)
