"""
TeaChain Desktop Backend Entry Point
=====================================
This is the PyInstaller entry point for the Windows desktop build.
It configures SQLite mode, creates tables, mounts the React frontend
as static files, and starts uvicorn on 127.0.0.1:8001.

IMPORTANT: This file MUST live in the project root (same level as app/)
so that Python can resolve `from app.xxx import ...`.

Build command (run from the project root):
  pyinstaller teachain_backend.py --onefile --name teachain-backend ^
    --hidden-import aiosqlite ^
    --hidden-import sqlalchemy.dialects.sqlite ^
    --hidden-import sqlalchemy.dialects.sqlite.aiosqlite ^
    --hidden-import python_multipart ^
    --add-data "frontend/dist;frontend_dist" ^
    --noconfirm
"""

import asyncio
import os
import sys

# ---------------------------------------------------------------------------
# 1. Resolve paths (works in dev and inside PyInstaller bundle)
# ---------------------------------------------------------------------------
if getattr(sys, "frozen", False):
    # Running as compiled .exe — sys._MEIPASS is the temp extraction dir
    BUNDLE_DIR = sys._MEIPASS
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BUNDLE_DIR = os.path.dirname(os.path.abspath(__file__))
    BASE_DIR = BUNDLE_DIR

# Database lives next to the .exe (persistent across runs)
DB_PATH = os.path.join(BASE_DIR, "teachain.db")
DATABASE_URL = f"sqlite+aiosqlite:///{DB_PATH}"

# Frontend dist directory
FRONTEND_DIST = os.path.join(BUNDLE_DIR, "frontend_dist")
if not os.path.isdir(FRONTEND_DIST):
    # Dev fallback — try frontend/dist relative to project root
    FRONTEND_DIST = os.path.join(BASE_DIR, "frontend", "dist")

# ---------------------------------------------------------------------------
# 2. Inject environment BEFORE any app imports
# ---------------------------------------------------------------------------
os.environ["DATABASE_URL"] = DATABASE_URL
os.environ.setdefault("JWT_SECRET", "teachain-desktop-local-secret-key-2026")
os.environ.setdefault("JWT_ALGORITHM", "HS256")
os.environ.setdefault("JWT_EXPIRY_HOURS", "168")  # 7 days for desktop
os.environ.setdefault("FRONTEND_URL", "http://127.0.0.1:8001")
os.environ.setdefault("AT_API_KEY", "")
os.environ.setdefault("AT_USERNAME", "")

# ---------------------------------------------------------------------------
# 3. Import app and initialise database
# ---------------------------------------------------------------------------
from app.database import Base, engine
from app.models import *  # noqa: F401,F403 — registers all models with Base


async def init_db():
    """Create all tables on first run (no Alembic needed for desktop)."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    print(f"[TeaChain] Database ready: {DB_PATH}")


# ---------------------------------------------------------------------------
# 4. Mount React frontend as static files
# ---------------------------------------------------------------------------
from app.main import app
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

if os.path.isdir(FRONTEND_DIST):
    # Serve static assets (JS, CSS, images)
    assets_dir = os.path.join(FRONTEND_DIST, "assets")
    if os.path.isdir(assets_dir):
        app.mount("/assets", StaticFiles(directory=assets_dir), name="static-assets")

    # Catch-all: serve index.html for any non-API route (SPA routing)
    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        """Serve the React SPA for all non-API routes."""
        # Don't intercept API routes
        if full_path.startswith("api/"):
            return

        file_path = os.path.join(FRONTEND_DIST, full_path)
        if os.path.isfile(file_path):
            return FileResponse(file_path)
        # Default to index.html for client-side routing
        return FileResponse(os.path.join(FRONTEND_DIST, "index.html"))

    print(f"[TeaChain] Frontend mounted from: {FRONTEND_DIST}")
else:
    print(f"[TeaChain] WARNING: Frontend dist not found at {FRONTEND_DIST}")
    print("[TeaChain] The API will run but no frontend will be served.")

# ---------------------------------------------------------------------------
# 5. Run the server
# ---------------------------------------------------------------------------
def main():
    import uvicorn

    # Initialise database tables
    asyncio.run(init_db())

    print("[TeaChain] Starting server on http://127.0.0.1:8001")
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=8001,
        log_level="info",
        # Single worker for desktop (SQLite doesn't handle concurrent writers well)
        workers=1,
    )


if __name__ == "__main__":
    main()
