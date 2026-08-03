"""Vercel serverless entry point.

Vercel's Python runtime looks for a module-level ASGI callable named ``app``.
Requests reach this function through the rewrites in ``vercel.json``; the
original request path is preserved, so the FastAPI router still sees
``/api/v1/...`` and the docs routes still resolve.
"""

import os
import sys
from pathlib import Path

# `backend/` must be importable before any `app.*` import resolves.
BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Serverless invocations are short-lived; JSON logs are what the platform
# collects, and a cold start should not expect a .env file to be present.
os.environ.setdefault("DEBUG", "false")

from app.main import app  # noqa: E402 — Vercel detects the `app` callable

__all__ = ["app"]
