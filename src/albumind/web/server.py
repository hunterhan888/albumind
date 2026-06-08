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

import json
import base64
import time

import httpx

from albumind.config import load_config
from albumind.search import SearchEngine
from albumind.storage import Storage
from pydantic import BaseModel

logger = logging.getLogger(__name__)

app = FastAPI(title="Albumind", version="0.1.0")

# Mount static files
static_dir = Path(__file__).parent / "static"
if static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

_engine: Optional[SearchEngine] = None


def get_engine() -> SearchEngine:
    global _engine
    if _engine is None:
        config = load_config()
        db_path = config.indexing.db_path
        _engine = SearchEngine(db_path)
    return _engine


@app.on_event("startup")
async def startup() -> None:
    config = load_config()
    db_path = config.indexing.db_path
    if not Path(db_path).exists():
        logger.warning(
            "Database not found at %s. Search will return errors.",
            db_path,
        )


@app.get("/api/health")
async def health() -> dict:
    return {"status": "ok", "service": "albumind"}


@app.get("/api/photos")
async def list_photos(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> dict:
    config = load_config()
    db_path = config.indexing.db_path

    if not Path(db_path).exists():
        return {"page": page, "page_size": page_size, "total": 0, "total_pages": 0, "photos": []}

    storage = Storage(db_path)
    storage.initialize()
    total = storage.conn.execute("SELECT COUNT(*) as c FROM photos").fetchone()["c"]
    total_pages = max(1, (total + page_size - 1) // page_size)
    offset = (page - 1) * page_size

    rows = storage.conn.execute(
        "SELECT id, file_path, caption_short, scene FROM photos ORDER BY id DESC LIMIT ? OFFSET ?",
        (page_size, offset),
    ).fetchall()
    storage.close()

    photos = []
    for row in rows:
        fp = row["file_path"] or ""
        photos.append({
            "id": row["id"],
            "file_name": Path(fp).name,
            "photo_url": f"/api/photos/{fp}",
            "caption_short": row["caption_short"] or "",
            "scene": row["scene"] or "",
        })

    return {"page": page, "page_size": page_size, "total": total, "total_pages": total_pages, "photos": photos}


@app.get("/api/search")
async def search(
    q: str = Query(..., description="Search query"),
    limit: int = Query(20, ge=1, le=100),
    threshold: int = Query(3, ge=0, le=100),
    vector: bool = Query(False),
) -> dict:
    try:
        engine = get_engine()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to initialize search engine: {e}")

    if not q.strip():
        raise HTTPException(status_code=400, detail="Query parameter 'q' is required")

    try:
        results = engine.search(query=q, limit=limit, threshold=threshold, force_vector=vector)
    except Exception as e:
        logger.error("Search failed: %s", e)
        raise HTTPException(status_code=500, detail=f"Search failed: {e}")

    return {
        "query": q,
        "total": results.total_count,
        "duration_ms": round(results.duration_ms, 1),
        "search_type": results.search_type,
        "results": [
            {
                "rank": r.rank,
                "id": r.photo_id,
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


class SearchLLMRequest(BaseModel):
    q: str
    limit: int = 20


@app.post("/api/search/llm")
async def search_llm(req: SearchLLMRequest) -> dict:
    """Semantic search using DeepSeek V4 Flash."""
    cfg = load_config()
    if not cfg.search.deepseek_api_key:
        raise HTTPException(
            status_code=501,
            detail="DeepSeek API key not configured. "
            "Add [search] section to albumind.toml",
        )

    if not req.q.strip():
        raise HTTPException(
            status_code=400,
            detail="Query parameter 'q' is required",
        )

    try:
        engine = get_engine()
        start = time.time()
        ds_results = engine.deepseek_search(
            query=req.q, limit=req.limit
        )
        elapsed = (time.time() - start) * 1000

        if not ds_results:
            # Fallback to text search
            text_results = engine.search(
                query=req.q, limit=req.limit
            )
            return {
                "query": req.q,
                "total": text_results.total_count,
                "duration_ms": round(elapsed, 1),
                "search_type": "text",
                "llm_fallback": True,
                "results": [
                    {
                        "id": r.photo_id,
                        "file_name": r.file_name,
                        "photo_url": f"/api/photos/{r.file_path}",
                        "caption_short": r.caption_short,
                        "relevance_score": r.score,
                        "explanation": "",
                    }
                    for r in text_results.results
                ],
            }

        return {
            "query": req.q,
            "total": len(ds_results),
            "duration_ms": round(elapsed, 1),
            "search_type": "llm",
            "llm_fallback": False,
            "results": [
                {
                    "id": r.photo_id,
                    "file_name": r.file_name,
                    "photo_url": f"/api/photos/{r.file_path}",
                    "caption_short": r.caption_short,
                    "relevance_score": r.relevance_score,
                    "explanation": r.explanation,
                }
                for r in ds_results
            ],
        }
    except Exception as e:
        logger.error("DeepSeek search failed: %s", e)
        raise HTTPException(
            status_code=502,
            detail=f"DeepSeek search failed: {e}",
        )


@app.get("/api/search-llm-status")
async def search_llm_status() -> dict:
    """Check if DeepSeek API is configured and available."""
    cfg = load_config()
    return {"available": bool(cfg.search.deepseek_api_key)}


# Voice endpoint — disabled
@app.post("/api/voice")
async def voice_to_text():
    raise HTTPException(status_code=501, detail="语音输入功能暂不可用")


class PhotoUpdateRequest(BaseModel):
    caption_short: Optional[str] = None
    scene: Optional[str] = None
    tags: Optional[list[str]] = None


@app.get("/api/photos/{photo_id}")
async def get_photo(photo_id: int) -> dict:
    config = load_config()
    db_path = config.indexing.db_path
    if not Path(db_path).exists():
        raise HTTPException(status_code=404, detail="Database not found")

    storage = Storage(db_path)
    storage.initialize()
    row = storage.conn.execute("SELECT * FROM photos WHERE id = ?", (photo_id,)).fetchone()
    storage.close()

    if not row:
        raise HTTPException(status_code=404, detail="Photo not found")

    def parse_json(val):
        if isinstance(val, str):
            try: return json.loads(val)
            except: return val
        return val

    fp = row.get("file_path") or ""
    return {
        "id": row["id"],
        "file_name": Path(fp).name,
        "photo_url": f"/api/photos/{fp}",
        "caption_short": row.get("caption_short") or "",
        "caption_long": row.get("caption_long") or "",
        "scene": row.get("scene") or "",
        "tags": parse_json(row.get("tags")) or [],
        "main_subjects": parse_json(row.get("main_subjects")) or [],
        "activities": parse_json(row.get("activities")) or [],
        "style_labels": parse_json(row.get("style_labels")) or [],
        "quality_flags": parse_json(row.get("quality_flags")) or [],
        "people_count": row.get("people_count") or 0,
        "taken_at": row.get("taken_at") or "",
        "gps_lat": row.get("gps_lat"),
        "gps_lng": row.get("gps_lng"),
    }


@app.put("/api/photos/{photo_id}")
async def update_photo(photo_id: int, data: PhotoUpdateRequest) -> dict:
    config = load_config()
    db_path = config.indexing.db_path
    storage = Storage(db_path)
    storage.initialize()

    existing = storage.conn.execute("SELECT id FROM photos WHERE id = ?", (photo_id,)).fetchone()
    if not existing:
        storage.close()
        raise HTTPException(status_code=404, detail="Photo not found")

    updates = []
    params = []
    if data.caption_short is not None:
        updates.append("caption_short = ?")
        params.append(data.caption_short)
    if data.scene is not None:
        updates.append("scene = ?")
        params.append(data.scene)
    if data.tags is not None:
        updates.append("tags = ?")
        params.append(json.dumps(data.tags, ensure_ascii=False))

    if not updates:
        storage.close()
        return {"status": "ok", "updated": []}

    params.append(photo_id)
    storage.conn.execute(f"UPDATE photos SET {', '.join(updates)} WHERE id = ?", params)
    storage.conn.commit()
    storage.close()
    return {"status": "ok", "updated": [u.split(" = ")[0] for u in updates]}


@app.get("/api/photos/{path:path}")
async def serve_photo(path: str) -> FileResponse:
    photo_path = Path(path)
    if not photo_path.is_absolute():
        photo_path = Path.cwd() / photo_path
    photo_path = photo_path.resolve()
    project_root = Path.cwd().resolve()
    if not str(photo_path).startswith(str(project_root)):
        raise HTTPException(status_code=403, detail="Access denied")
    if not photo_path.exists():
        raise HTTPException(status_code=404, detail="Photo not found")
    return FileResponse(str(photo_path))


@app.get("/api/stats")
async def stats() -> dict:
    config = load_config()
    db_path = config.indexing.db_path
    if not Path(db_path).exists():
        raise HTTPException(status_code=404, detail=f"Database not found at {db_path}")
    storage = Storage(db_path)
    storage.initialize()
    result = storage.get_stats()
    storage.close()
    return result


@app.get("/")
async def index() -> HTMLResponse:
    static_dir = Path(__file__).parent / "static"
    html_path = static_dir / "index.html"
    if not html_path.exists():
        return HTMLResponse("<html><body><h1>Albumind</h1><p>Frontend not built.</p></body></html>")
    return HTMLResponse(html_path.read_text(encoding="utf-8"))


def main() -> None:
    import uvicorn
    config = load_config()
    port = int(os.environ.get("ALBUMIND_PORT", "8000"))
    host = os.environ.get("ALBUMIND_HOST", "0.0.0.0")
    logger.info("Starting Albumind web server on %s:%s", host, port)
    uvicorn.run("albumind.web.server:app", host=host, port=port, reload=False, log_level="info")


if __name__ == "__main__":
    main()
