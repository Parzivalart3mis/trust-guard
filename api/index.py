"""Vercel serverless entry point — routes all requests to the FastAPI app."""

import sys
import os

# Add backend/ to path so `app.*` imports resolve
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))

from app.main import app  # noqa: F401 — Vercel detects the `app` ASGI callable
