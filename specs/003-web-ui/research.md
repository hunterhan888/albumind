# Research: Web UI

## Technical Decisions

### Web Framework

**Decision**: FastAPI with uvicorn.

**Rationale**:
- FastAPI is async-first, ideal for serving static files + API concurrently
- Built-in data validation via Pydantic (already a dependency)
- Auto-generated OpenAPI docs at `/docs` — useful for debugging
- uvicorn is production-grade ASGI server, single-command startup
- Lightweight — no Django overhead for a single-page app

**Alternatives considered**:
- Flask (sync, slower for file serving, more boilerplate for validation)
- Django (overkill for single-page app)
- Node.js/Express (would require a second runtime)

### Frontend Architecture

**Decision**: Static HTML/CSS/JS (no framework).

**Rationale**:
- No build step, no npm, no node_modules
- Single HTML file + CSS + JS — loads instantly
- Easy to modify and demo
- All logic is: search box → API call → render results
- Voice input uses native Web Speech API (no library needed)

**Alternatives considered**:
- React/Vue/Svelte (overkill for a single search page, requires build tooling)
- HTMX (htmx.org — interesting but adds dependency for little gain)
- Jinja2 templates (server-rendered, but requires reload for each search)

### Photo Serving Strategy

**Decision**: FastAPI serves photo files via `StaticFiles` or a custom endpoint.

**Two approaches considered**:
- **Symlink/copy photos into static dir** (simple but duplicates storage)
- **Dynamic file serving endpoint** `/photos/{file_path:path}` (no duplication)

**Decision**: Dynamic endpoint. FastAPI reads the file from the original path and serves it. The search result includes a `photo_url` that the frontend can use directly. To avoid path traversal issues, we validate that the path is under the indexed photo directory.

### Voice Input

**Decision**: Browser Web Speech API (`SpeechRecognition`).

**Rationale**:
- Built into Chrome/Edge — no API key, no external service
- Supports Chinese (`zh-CN`) and English
- Continuous mode with interim results for real-time feedback
- Falls back gracefully on unsupported browsers

**Implementation**:
- Microphone button in the search box
- On click: request mic permission, start listening
- On result: populate search box, auto-submit on end
- On unsupported browser: hide mic button with tooltip

### Search API Design

**Decision**: Single REST endpoint `GET /api/search?q=query&limit=20`.

**Rationale**:
- Simple, cacheable, stateless
- Reuses SearchEngine from Phase 2 directly
- Returns JSON with photo URLs, metadata, scores
- Frontend renders results from JSON response

**Response format**:
```json
{
  "query": "海滩",
  "total": 5,
  "duration_ms": 12,
  "search_type": "text",
  "results": [
    {
      "rank": 1,
      "file_name": "beach.jpg",
      "photo_url": "/photos/beach.jpg",
      "caption_short": "沙滩日落",
      "scene": "户外",
      "tags": ["沙滩", "日落"],
      "score": 95
    }
  ]
}
```

### UI Layout

**Decision**: Clean, minimal one-page design.

- Top: centered search box with microphone button
- Middle: result grid (responsive, auto-columns)
- Click thumbnail: overlay modal with large photo + metadata
- Empty state: centered search prompt with example queries
- Error state: message with retry button

## Alternatives Considered (Summary)

| Alternative | Rejected Because |
|-------------|-----------------|
| Flask | Sync, slower, more boilerplate |
| Django | Overkill for single-page app |
| React/Vue | Build tooling overhead for a search page |
| HTMX | Extra dependency, not needed |
| Thumbnail pre-generation | Over-engineering for 1,000 photos |
| Photo copy/static serving | Duplicates storage; dynamic serving is cleaner |
| External speech API | Web Speech API is built-in and free |
