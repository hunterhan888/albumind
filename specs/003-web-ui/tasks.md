---
description: "Task list for Web UI (Phase 3)"
---

# Tasks: Web UI (Phase 3)

**Input**: Design documents from `specs/003-web-ui/`

**Prerequisites**: plan.md (required), spec.md (required), research.md, contracts/

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story?] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (e.g., US1, US2, US3)
- Include exact file paths in descriptions

## Path Conventions

- Web UI lives in `src/albumind/web/`, static files in `src/albumind/web/static/`

---

## Phase 1: Setup

**Purpose**: Install web dependencies and create project structure

- [ ] T001 Install FastAPI and uvicorn: `pip install fastapi uvicorn`; add to `pyproject.toml` dependencies
- [ ] T002 Create `src/albumind/web/` package with `__init__.py`, `server.py`, `static/`, `templates/` directories
- [ ] T003 Create photo data migration script: `src/albumind/web/migrate.py` — update existing `photos` table `file_path` values to absolute paths if relative (needed for HTTP serving)

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: FastAPI server skeleton that must exist before any user story

**⚠️ CRITICAL**: No web functionality works until the server is running

- [ ] T004 Create `src/albumind/web/server.py` with FastAPI app: configure CORS, static file mounting for `/static`, health check endpoint `GET /api/health`; add `uvicorn.run()` main block; add `if __name__ == "__main__"` entry point [FR-001]
- [ ] T005 Implement `GET /api/photos/{path:path}` endpoint in `server.py`: serve photo files from local filesystem; validate path to prevent directory traversal (ensure path is under the project directory) [FR-004]
- [ ] T006 Implement `GET /api/stats` endpoint in `server.py`: reuse Storage.get_stats() to return indexing statistics JSON [per contracts/README.md]

**Checkpoint**: Server starts, serves static files, and photo serving works

---

## Phase 3: User Story 1 — Web Search (Priority: P1) 🎯 MVP

**Goal**: User opens a browser, types a search query, sees photo thumbnails in a grid

**Independent Test**: Open `http://localhost:8000`, type "海滩", press Enter → photo thumbnails appear with captions and scores. No page reload.

### Implementation

- [ ] T007 [P] [US1] Implement `GET /api/search` endpoint in `src/albumind/web/server.py`: accept `q` (required), `limit`, `threshold`, `vector` params; instantiate SearchEngine; call `search()`; return JSON response per contracts/README.md [FR-002, FR-003]
- [ ] T008 [P] [US1] Create `src/albumind/web/static/index.html`: search page layout with header ("Albumind — 自然语言照片搜索"), search box, placeholder results area, loading indicator; link to style.css and app.js [FR-001]
- [ ] T009 [P] [US1] Create `src/albumind/web/static/style.css`: clean minimal design per contracts (centered search box, responsive thumbnail grid, cards with caption/scene/score, loading spinner, dark/light friendly) [FR-005]
- [ ] T010 [US1] Create `src/albumind/web/static/app.js`: search function calling `/api/search`, render results as thumbnail grid, handle empty state ("未找到匹配的照片"), handle errors (database missing, network error), no page reload on search [FR-005, FR-009, FR-010, FR-011]

**Checkpoint**: Web search works — user can type, see results, no page reload

---

## Phase 4: User Story 2 — Voice Input (Priority: P1)

**Goal**: User clicks microphone button, speaks query, text appears in search box, search auto-executes

**Independent Test**: Click 🎤, speak "日落", see transcribed text in search box, results appear automatically.

### Implementation

- [ ] T011 [US2] Add microphone button to `index.html`: button with 🎤 icon next to search input, with `id="mic-btn"` [FR-006]
- [ ] T012 [US2] Implement voice input in `app.js`: use Web Speech API (`SpeechRecognition`), set lang to `zh-CN`, start on mic click, populate search box on result, auto-submit on end; hide mic button on unsupported browsers with a tooltip [FR-006]

**Checkpoint**: Voice search works in Chrome/Edge

---

## Phase 5: User Story 3 — Photo Preview (Priority: P2)

**Goal**: User clicks a thumbnail, sees a large version with metadata in an overlay

**Independent Test**: Search for something, click a thumbnail → large photo + caption/scene/tags/score displayed in overlay.

### Implementation

- [ ] T013 [P] [US3] Add photo preview overlay HTML to `index.html`: modal div with image, caption, scene, tags, score, close button; hidden by default [FR-007]
- [ ] T014 [P] [US3] Add overlay styles to `style.css`: full-screen semi-transparent backdrop, centered modal, image max-width 90vw, metadata panel [FR-007]
- [ ] T015 [US3] Implement photo preview logic in `app.js`: click handler on thumbnails to open overlay, populate with photo_url + metadata, close on Escape/outside-click/close-button [FR-007]

**Checkpoint**: All user stories functional

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Error handling, edge cases, and final touches

- [ ] T016 Implement startup database check in `src/albumind/web/server.py`: on startup, verify albumind.db exists; if not, log a warning but start anyway (the search endpoint will return a proper error)
- [ ] T017 Add HTML sanitization in `app.js`: escape user input and search results before inserting into DOM to prevent XSS [FR-011]
- [ ] T018 Add loading states to `app.js`: show spinner during search, disable search button, show "搜索中..." text; handle timeout errors [US1 edge cases]
- [ ] T019 Create `tests/test_web.py` with FastAPI TestClient: test `/api/health`, `/api/search`, `/api/photos/`, `/api/stats` endpoints; test empty query returns 400; test missing database returns proper error
- [ ] T020 Add example search suggestions to `index.html`: below the search box show clickable example queries like "海滩 • 日落 • 夜景 • 跑步" to help new users [UX polish]
- [ ] T021 Final README updates in `README.md`: add web UI section with setup and usage instructions

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies
- **Foundational (Phase 2)**: Depends on Setup — BLOCKS all web features
- **Phase 3 (US1)**: Depends on Foundational — core web search
- **Phase 4 (US2)**: Depends on Phase 3 (voice UI extends the search page)
- **Phase 5 (US3)**: Depends on Phase 3 (preview uses search results grid)
- **Phase 6 (Polish)**: Depends on all desired phases complete

### Parallel Opportunities

- T007/T008/T009 can run in parallel (API endpoint, HTML, CSS)
- T013/T014 can run in parallel (HTML modal + CSS styles)
- T019/T020/T021 can run in parallel (tests, examples, docs)

---

## Implementation Strategy

### MVP First (Web Search Only)

1. Phase 1: Setup + install deps
2. Phase 2: Server skeleton
3. Phase 3: Web search (US1)
4. **STOP and VALIDATE**: Open browser, search, see results
5. Demo-ready — search works!

### Incremental Delivery

1. Web search (MVP) → validates the core interaction
2. Voice input → cool demo feature
3. Photo preview → completes the UX
4. Polish → error handling, suggestions, tests
