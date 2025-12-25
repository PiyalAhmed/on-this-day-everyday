"""
Chronous Web Routes
===================
FastAPI routes for the web dashboard and API.
"""

from .dashboard import router as dashboard_router
from .api import router as api_router
from .youtube import router as youtube_router

__all__ = [
    "dashboard_router",
    "api_router",
    "youtube_router",
]
