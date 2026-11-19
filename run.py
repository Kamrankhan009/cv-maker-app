"""Start the CV Maker API. Run from the backend folder: python run.py"""

import os

import uvicorn

from app.core.config import get_settings

if __name__ == "__main__":
    settings = get_settings()
    reload = settings.debug and not settings.is_production
    # reload and workers>1 are mutually exclusive in uvicorn
    workers = 1 if reload else int(os.getenv("WEB_CONCURRENCY", "2"))
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=reload,
        workers=workers,
    )
