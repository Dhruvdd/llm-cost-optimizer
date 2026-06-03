"""LLM Cost Optimizer backend API.

Ensures the bundled SDK (under ``sdk/``) is importable when the backend is run
straight from the repository (``uvicorn api.app.main:app``) without a separate
``pip install`` of the SDK. This lets the API reuse the SDK's pricing tables as
the single source of truth.
"""

import os
import sys

_SDK_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sdk")
if _SDK_PATH not in sys.path:
    sys.path.insert(0, _SDK_PATH)
