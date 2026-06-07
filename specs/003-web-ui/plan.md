# Implementation Plan: Web UI

**Branch**: `003-web-ui` | **Date**: 2026-06-07 | **Spec**: [specs/003-web-ui/spec.md](specs/003-web-ui/spec.md)

**Input**: Feature specification from `specs/003-web-ui/spec.md`

## Summary

Build a web interface for Albumind: FastAPI backend wraps the existing SearchEngine, serves photo files via HTTP, and provides a search API. A single-page HTML/CSS/JS frontend provides a search box (with voice input), thumbnail grid, and photo preview overlay. Design goals: clean, fast, interview-demo-ready.

## Technical Context

**Language/Version**: Python 3.10+ (same as Phase 1/2), HTML5/CSS3/ES6 (frontend)

**Primary Dependencies**:
- **FastAPI** (web framework, async)
- **uvicorn** (ASGI server)
- **jinja2** (template rendering) or pure HTML static file
- **httpx** (already in Phase 1, for internal calls if needed)
- **Existing**: click, sqlite3, pydantic, structlog

**Storage**: Reuses Phase 2 SQLite database. No new tables. Photo files served from local filesystem.

**Testing**: pytest + httpx (for FastAPI test client)

**Target Platform**: Linux (including WSL2), macOS — browser-accessible at `http://localhost:8000`

**Project Type**: Web application (FastAPI backend + static HTML/CSS/JS frontend)

**Performance Goals**:
- Search API response: <500ms for text search on 1,000 photos
- Page load time: <1s first meaningful paint
- Thumbnail loading: <2s for 20 thumbnails

**Constraints**:
- Must run locally (no deployment needed for demo)
- Must not modify existing CLI functionality
- Voice input depends on browser SpeechRecognition API (Chrome/Edge recommended)
- Photo files must be accessible via HTTP (local file serving)

**Scale/Scope**: Single-user local web app. No auth, no multi-user, no cloud.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Assessment |
|-----------|------------|
| I. 索引时烧钱，搜索时省钱 | ✅ Same search engine, same cost model. Web UI is just a new frontend. |
| III. 两级过滤设计 | ✅ Search still uses FTS5 → CLIP two-stage pipeline. |
| IV. Agent 用于索引编排 | ✅ No Agent in search. Web UI calls same local SearchEngine. |
| V. 隐私优先与功能聚焦 | ✅ All data stays local. No external services. Phone home: 0. |

**Gate status**: ✅ PASS — no violations. Web UI is a presentation layer over the existing search engine.

## Project Structure

### Documentation (this feature)

```text
specs/003-web-ui/
├── plan.md              # This file
├── research.md          # Phase 0 output (technical decisions)
├── quickstart.md        # Validation guide
├── contracts/           # REST API contract
├── checklists/          # Spec quality checklist
└── tasks.md             # Phase 2 output
```

### Source Code (repository root)

Web UI lives alongside the existing CLI code. No new top-level directories.

```text
src/albumind/
├── web/                 # NEW: Web application package
│   ├── __init__.py
│   ├── server.py        # FastAPI app, routes, startup
│   ├── static/          # Static frontend files
│   │   ├── index.html   # Main search page
│   │   ├── style.css    # Styles
│   │   └── app.js       # Frontend logic (search, voice, preview)
│   └── templates/       # Optional: Jinja2 templates (if not pure static)
├── ...                  # Unchanged from Phase 1/2 (main.py, search.py, etc.)
```

**Structure Decision**: Web UI is a `web/` subpackage inside `src/albumind/`. Backend (FastAPI) and frontend (static files) are co-located for simplicity. The existing CLI code is untouched.

## Complexity Tracking

> No violations — all choices are justified by the feature requirements and project constitution. No Complexity Tracking required.
