"""FastAPI web server for Albumind.

Provides a web-based search interface for the Albumind photo search engine.
"""

import logging
import os
import sys
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from albumind.config import load_config
from albumind.search import SearchEngine
from albumind.storage import Storage

logger = logging.getLogger(__name__)

app = FastAPI(title="Albumind", version="0.1.0")

# Mount static files
static_dir = Path(__file__).parent / "static"
if static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

# Global search engine instance (lazy initialized)
_engine: Optional[SearchEngine] = None


def get_engine() -> SearchEngine:
    """Get or create the SearchEngine instance."""
    global _engine
    if _engine is None:
        config = load_config()
        db_path = config.indexing.db_path
        _engine = SearchEngine(db_path)
    return _engine


@app.on_event("startup")
async def startup() -> None:
    """Verify database exists on startup."""
    config = load_config()
    db_path = config.indexing.db_path
    if not Path(db_path).exists():
        logger.warning(
            "Database not found at %s. "
            "Run `albumind index` first. "
            "Search will return errors until database exists.",
            db_path,
        )


@app.get("/api/health")
async def health() -> dict:
    """Health check endpoint."""
    return {"status": "ok", "service": "albumind"}


@app.get("/api/photos")
async def list_photos(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(
        20, ge=1, le=100, description="Photos per page"
    ),
) -> dict:
    """Get paginated list of all indexed photos.

    Returns photos ordered by most recent first.
    """
    config = load_config()
    db_path = config.indexing.db_path

    if not Path(db_path).exists():
        return {
            "page": page,
            "page_size": page_size,
            "total": 0,
            "total_pages": 0,
            "photos": [],
        }

    storage = Storage(db_path)
    storage.initialize()

    # Get total count
    total = storage.conn.execute(
        "SELECT COUNT(*) as c FROM photos"
    ).fetchone()["c"]

    total_pages = max(1, (total + page_size - 1) // page_size)
    offset = (page - 1) * page_size

    rows = storage.conn.execute(
        """
        SELECT id, file_path, caption_short, scene
        FROM photos
        ORDER BY id DESC
        LIMIT ? OFFSET ?
        """,
        (page_size, offset),
    ).fetchall()

    storage.close()

    photos = []
    for row in rows:
        file_path = row["file_path"] or ""
        file_name = Path(file_path).name if file_path else ""
        photos.append({
            "id": row["id"],
            "file_name": file_name,
            "photo_url": f"/api/photos/{file_path}",
            "caption_short": row["caption_short"] or "",
            "scene": row["scene"] or "",
        })

    return {
        "page": page,
        "page_size": page_size,
        "total": total,
        "total_pages": total_pages,
        "photos": photos,
    }


@app.get("/api/search")
async def search(
    q: str = Query(..., description="Search query"),
    limit: int = Query(20, ge=1, le=100, description="Max results"),
    threshold: int = Query(
        3, ge=0, le=100, description="Text match threshold for vector fallback"
    ),
    vector: bool = Query(False, description="Force vector search"),
) -> dict:
    """Search photos using natural language.

    Returns JSON with matching photos, metadata, and timing info.
    """
    try:
        engine = get_engine()
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to initialize search engine: {e}",
        )

    if not q.strip():
        raise HTTPException(
            status_code=400,
            detail="Query parameter 'q' is required",
        )

    try:
        results = engine.search(
            query=q,
            limit=limit,
            threshold=threshold,
            force_vector=vector,
        )
    except Exception as e:
        logger.error("Search failed: %s", e)
        raise HTTPException(
            status_code=500,
            detail=f"Search failed: {e}",
        )

    response = {
        "query": q,
        "total": results.total_count,
        "duration_ms": round(results.duration_ms, 1),
        "search_type": results.search_type,
        "results": [
            {
                "rank": r.rank,
                "file_name": r.file_name,
                "photo_url": f"/api/photos/{r.file_path}",
                "caption_short": r.caption_short,
                "caption_long": r.caption_long,
                "scene": r.scene,
                "tags": r.tags,
                "score": min(100, int(r.score * 100)),
                "search_type": r.search_type,
            }
            for r in results.results
        ],
    }

    return response


@app.get("/api/photos/{path:path}")
async def serve_photo(path: str) -> FileResponse:
    """Serve a photo file for browser display.

    Validates the path to prevent directory traversal.
    """
    # Resolve path and ensure it's under project root
    photo_path = Path(path)
    if not photo_path.is_absolute():
        photo_path = Path.cwd() / photo_path

    photo_path = photo_path.resolve()

    # Security: prevent directory traversal
    project_root = Path.cwd().resolve()
    if not str(photo_path).startswith(str(project_root)):
        raise HTTPException(
            status_code=403,
            detail="Access denied",
        )

    if not photo_path.exists():
        raise HTTPException(
            status_code=404,
            detail="Photo not found",
        )

    return FileResponse(str(photo_path))


@app.get("/api/stats")
async def stats() -> dict:
    """Get indexing statistics."""
    config = load_config()
    db_path = config.indexing.db_path

    if not Path(db_path).exists():
        raise HTTPException(
            status_code=404,
            detail=f"Database not found at {db_path}. "
            "Run `albumind index` first.",
        )

    storage = Storage(db_path)
    storage.initialize()
    result = storage.get_stats()
    storage.close()
    return result


@app.get("/")
async def index() -> HTMLResponse:
    """Serve the main web page."""
    static_dir = Path(__file__).parent / "static"
    html_path = static_dir / "index.html"

    if not html_path.exists():
        return HTMLResponse(
            "<html><body><h1>Albumind</h1>"
            "<p>Frontend not built. Run /speckit.implement first.</p>"
            "</body></html>"
        )

    return HTMLResponse(html_path.read_text(encoding="utf-8"))


def main() -> None:
    """Run the web server."""
    import uvicorn

    config = load_config()
    port = int(os.environ.get("ALBUMIND_PORT", "8000"))
    host = os.environ.get("ALBUMIND_HOST", "0.0.0.0")

    logger.info("Starting Albumind web server on %s:%s", host, port)
    uvicorn.run(
        "albumind.web.server:app",
        host=host,
        port=port,
        reload=False,
        log_level="info",
    )


if __name__ == "__main__":
    main()
