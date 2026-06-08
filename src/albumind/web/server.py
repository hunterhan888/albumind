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
import subprocess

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


class VoiceRequest(BaseModel):
    audio_data: str  # base64 encoded wav audio


@app.post("/api/voice")
async def voice_to_text(req: VoiceRequest) -> dict:
    """Convert speech audio to text using Doubao streaming ASR.

    Uses Volcengine SAUC binary WebSocket protocol:
    - Binary frames with custom header + gzip-compressed JSON payload
    - Auth via HTTP headers (X-Api-*)
    - v3 endpoint with sequential audio segments
    """
    config = load_config()
    vc = config.voice

    app_key = vc.app_id
    access_key = vc.access_token

    if not app_key or not access_key:
        raise HTTPException(
            status_code=400,
            detail="Voice API not configured. Check albumind.toml [voice]",
        )

    try:
        audio_bytes = base64.b64decode(req.audio_data)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid audio data")

    import gzip
    import struct
    import uuid
    import json as json_mod
    import asyncio

    # Convert browser audio to WAV using ffmpeg
    # Try multiple input format options for robustness
    converted = None
    for fmt in [None, "webm", "matroska", "ogg"]:
        try:
            cmd = ["ffmpeg", "-y"]
            if fmt:
                cmd += ["-f", fmt]
            cmd += ["-i", "pipe:0",
                    "-acodec", "pcm_s16le", "-ac", "1", "-ar", "16000",
                    "-f", "wav", "pipe:1"]
            proc = subprocess.run(cmd, input=audio_bytes,
                                  capture_output=True, timeout=10)
            if proc.returncode == 0 and len(proc.stdout) > 44:
                converted = proc.stdout
                logger.info("Audio converted with fmt=%s", fmt or "auto")
                break
        except Exception:
            continue

    if converted:
        audio_bytes = converted
    else:
        logger.warning("All ffmpeg conversion attempts failed")

    ws_url = vc.api_url or "wss://openspeech.bytedance.com/api/v3/sauc/bigmodel_async"
    reqid = str(uuid.uuid4())
    seq = 1

    def _build_header(msg_type: int, flags: int, serial: int = 1, compress: int = 1) -> bytes:
        """Build the 4-byte binary header."""
        h = bytearray()
        h.append((1 << 4) | 1)           # protocol version + header size
        h.append((msg_type << 4) | flags)  # message type + flags
        h.append((serial << 4) | compress) # serialization + compression
        h.append(0x00)                     # reserved
        return bytes(h)

    def _build_full_request() -> bytes:
        nonlocal seq
        payload = {
            "user": {"uid": "albumind"},
            "audio": {
                "format": "wav",
                "codec": "raw",
                "rate": 16000, "bits": 16, "channel": 1,
            },
            "request": {
                "model_name": "bigmodel",
                "enable_itn": True,
                "enable_punc": True,
                "enable_ddc": True,
                "show_utterances": True,
            },
        }
        payload_bytes = json_mod.dumps(payload).encode()
        compressed = gzip.compress(payload_bytes)

        header = _build_header(
            msg_type=0b0001,       # CLIENT_FULL_REQUEST
            flags=0b0001,          # POS_SEQUENCE
        )
        frame = bytearray()
        frame.extend(header)
        frame.extend(struct.pack(">i", seq))
        frame.extend(struct.pack(">I", len(compressed)))
        frame.extend(compressed)
        seq += 1
        return bytes(frame)

    def _build_audio_segment(segment: bytes, is_last: bool = False) -> bytes:
        nonlocal seq
        if is_last:
            flags = 0b0011  # NEG_WITH_SEQUENCE
            s = -seq
        else:
            flags = 0b0001  # POS_SEQUENCE
            s = seq

        header = _build_header(
            msg_type=0b0010,       # CLIENT_AUDIO_ONLY_REQUEST
            flags=flags,
        )
        compressed = gzip.compress(segment)

        frame = bytearray()
        frame.extend(header)
        frame.extend(struct.pack(">i", s))
        frame.extend(struct.pack(">I", len(compressed)))
        frame.extend(compressed)
        if not is_last:
            seq += 1
        return bytes(frame)

    def _parse_response(msg: bytes) -> dict:
        """Parse binary response from server."""
        if len(msg) < 4:
            return {"code": -1, "text": ""}

        header_size = msg[0] & 0x0f
        msg_type = msg[1] >> 4
        flags = msg[1] & 0x0f
        compression = msg[2] & 0x0f

        payload = msg[header_size * 4:]

        result = {"code": 0, "text": "", "is_last": False}

        # Parse flags
        if flags & 0x01:
            if len(payload) >= 4:
                result["payload_sequence"] = struct.unpack(">i", payload[:4])[0]
                payload = payload[4:]
        if flags & 0x02:
            result["is_last"] = True
        if flags & 0x04:
            if len(payload) >= 4:
                result["event"] = struct.unpack(">i", payload[:4])[0]
                payload = payload[4:]

        # Parse payload size for response messages
        if msg_type == 0b1001:  # SERVER_FULL_RESPONSE
            if len(payload) >= 4:
                result["payload_size"] = struct.unpack(">I", payload[:4])[0]
                payload = payload[4:]
        elif msg_type == 0b1111:  # SERVER_ERROR_RESPONSE
            if len(payload) >= 8:
                result["code"] = struct.unpack(">i", payload[:4])[0]
                result["payload_size"] = struct.unpack(">I", payload[4:8])[0]
                payload = payload[8:]

        if not payload:
            return result

        # Decompress
        if compression == 1:
            try:
                payload = gzip.decompress(payload)
            except Exception:
                return result

        # Parse JSON
        try:
            data = json_mod.loads(payload.decode("utf-8"))
            result["data"] = data
            # Extract text
            text_parts = []
            if "result" in data:
                for r in data["result"]:
                    for t in r.get("texts", []):
                        text_parts.append(t.get("text", ""))
                    text_parts.append(r.get("text", ""))
            result["text"] = "".join(text_parts)
        except Exception:
            pass

        return result

    # Read WAV info for segment sizing
    def _get_wav_info(wav_data: bytes) -> tuple:
        if len(wav_data) < 44:
            return (1, 2, 16000, len(wav_data) // 2)
        channels = struct.unpack("<H", wav_data[22:24])[0]
        sample_rate = struct.unpack("<I", wav_data[24:28])[0]
        bits = struct.unpack("<H", wav_data[34:36])[0]
        return (channels, bits // 8, sample_rate, 0)

    try:
        import aiohttp

        channels, samp_width, frame_rate, _ = _get_wav_info(audio_bytes)
        segment_size = channels * samp_width * frame_rate * 200 // 1000  # 200ms
        if segment_size <= 0:
            segment_size = 6400  # fallback: 200ms of 16kHz mono 16-bit

        headers = {
            "X-Api-Resource-Id": "volc.seedasr.sauc.duration",
            "X-Api-Request-Id": reqid,
            "X-Api-Access-Key": access_key,
            "X-Api-App-Key": app_key,
        }

        async with aiohttp.ClientSession() as session:
            async with session.ws_connect(
                ws_url, headers=headers, timeout=30.0,
                max_msg_size=10_000_000,
            ) as ws:
                # Step 1: Send full client request
                full_req = _build_full_request()
                await ws.send_bytes(full_req)

                # Step 2: Extract PCM data from WAV
                audio_data = audio_bytes
                if len(audio_data) > 44 and audio_data[:4] == b"RIFF":
                    # Extract PCM from WAV data chunk
                    pos = 12
                    while pos < len(audio_data) - 8:
                        chunk_id = audio_data[pos:pos+4]
                        chunk_size = struct.unpack("<I", audio_data[pos+4:pos+8])[0]
                        if chunk_id == b"data":
                            audio_data = audio_data[pos+8:pos+8+chunk_size]
                            break
                        pos += 8 + chunk_size

                # Send PCM segments
                for offset in range(0, len(audio_data), segment_size):
                    segment = audio_data[offset:offset + segment_size]
                    is_last = (offset + segment_size >= len(audio_data))
                    seg_frame = _build_audio_segment(segment, is_last=is_last)
                    await ws.send_bytes(seg_frame)
                    if not is_last:
                        await asyncio.sleep(0.1)

                # Step 3: Receive results
                result_text = ""
                async for msg in ws:
                    if msg.type == aiohttp.WSMsgType.BINARY:
                        resp = _parse_response(msg.data)
                        if resp["text"]:
                            result_text += resp["text"]
                        if resp.get("code", 0) != 0:
                            error_msg = ""
                            if "data" in resp:
                                error_msg = resp["data"].get("message", str(resp))
                            logger.error(
                                "Doubao ASR error: code=%d msg=%s",
                                resp["code"], error_msg,
                            )
                            if not result_text:
                                raise HTTPException(
                                    status_code=502,
                                    detail=f"Speech recognition failed: {error_msg}",
                                )
                            break
                        if resp["is_last"]:
                            break
                    elif msg.type == aiohttp.WSMsgType.CLOSED:
                        break
                    elif msg.type == aiohttp.WSMsgType.ERROR:
                        break

        if not result_text:
            raise HTTPException(
                status_code=502,
                detail="Speech recognition returned no text",
            )

        return {"text": result_text.strip()}

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Doubao ASR error: %s", e)
        raise HTTPException(
            status_code=502,
            detail=f"Speech recognition failed: {e}",
        )


class PhotoUpdateRequest(BaseModel):
    caption_short: Optional[str] = None
    scene: Optional[str] = None
    tags: Optional[list[str]] = None


@app.get("/api/photos/{photo_id}")
async def get_photo(photo_id: int) -> dict:
    """Get full details for a single photo."""
    config = load_config()
    db_path = config.indexing.db_path

    if not Path(db_path).exists():
        raise HTTPException(status_code=404, detail="Database not found")

    storage = Storage(db_path)
    storage.initialize()

    row = storage.conn.execute(
        "SELECT * FROM photos WHERE id = ?", (photo_id,)
    ).fetchone()
    storage.close()

    if not row:
        raise HTTPException(status_code=404, detail="Photo not found")

    import json
    def parse_json(val):
        if isinstance(val, str):
            try: return json.loads(val)
            except: return val
        return val

    file_path = row.get("file_path") or ""
    return {
        "id": row["id"],
        "file_name": Path(file_path).name,
        "photo_url": f"/api/photos/{file_path}",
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
    """Update a photo's editable fields."""
    config = load_config()
    db_path = config.indexing.db_path

    storage = Storage(db_path)
    storage.initialize()

    existing = storage.conn.execute(
        "SELECT id FROM photos WHERE id = ?", (photo_id,)
    ).fetchone()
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
        import json
        updates.append("tags = ?")
        params.append(json.dumps(data.tags, ensure_ascii=False))

    if not updates:
        storage.close()
        return {"status": "ok", "updated": []}

    params.append(photo_id)
    storage.conn.execute(
        f"UPDATE photos SET {', '.join(updates)} WHERE id = ?",
        params,
    )
    storage.conn.commit()
    storage.close()

    return {"status": "ok", "updated": [u.split(" = ")[0] for u in updates]}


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
