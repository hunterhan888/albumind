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

- [X] T001 Install FastAPI and uvicorn: `pip install fastapi uvicorn`; add to `pyproject.toml` dependencies
- [X] T002 Create `src/albumind/web/` package with `__init__.py`, `server.py`, `static/` directories
- [X] T003 Skip — photo paths are already absolute (resolved in scanner.py)

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: FastAPI server skeleton that must exist before any user story

**⚠️ CRITICAL**: No web functionality works until the server is running

- [X] T004 Create `src/albumind/web/server.py` with FastAPI app: health check, search API, photo serving, stats, main page; add main() entry point [FR-001]
- [X] T005 Implement `GET /api/photos/{path:path}` endpoint in `server.py`: serve photo files with path traversal protection [FR-004]
- [X] T006 Implement `GET /api/stats` endpoint in `server.py`: reuse Storage.get_stats() [per contracts/README.md]

**Checkpoint**: Server starts, serves static files, and photo serving works

---

## Phase 3: User Story 1 — Web Search (Priority: P1) 🎯 MVP

**Goal**: User opens a browser, types a search query, sees photo thumbnails in a grid

**Independent Test**: Open `http://localhost:8000`, type "海滩", press Enter → photo thumbnails appear with captions and scores. No page reload.

### Implementation

- [X] T007 [P] [US1] Implement `GET /api/search` endpoint in `src/albumind/web/server.py`: accept `q`, `limit`, `threshold`, `vector` params; return JSON per contracts [FR-002, FR-003]
- [X] T008 [P] [US1] Create `src/albumind/web/static/index.html`: search page with header, search box, example queries, results grid, photo modal [FR-001]
- [X] T009 [P] [US1] Create `src/albumind/web/static/style.css`: clean minimal design, responsive grid, cards, modal, spinner [FR-005]
- [X] T010 [US1] Create `src/albumind/web/static/app.js`: search via fetch, render grid, empty/error states, voice, preview, XSS-safe [FR-005, FR-009, FR-010, FR-011]

**Checkpoint**: Web search works — user can type, see results, no page reload

---

## Phase 4: User Story 2 — Voice Input (Priority: P1)

**Goal**: User clicks microphone button, speaks query, text appears in search box, search auto-executes

**Independent Test**: Click 🎤, speak "日落", see transcribed text in search box, results appear automatically.

### Implementation

- [X] T011 [US2] Add microphone button to `index.html`: button with 🎤 icon next to search input, with `id="mic-btn"` [FR-006]
- [X] T012 [US2] Implement voice input in `app.js`: use Web Speech API, zh-CN, auto-submit on end, graceful fallback [FR-006]

**Checkpoint**: Voice search works in Chrome/Edge

---

## Phase 5: User Story 3 — Photo Preview (Priority: P2)

**Goal**: User clicks a thumbnail, sees a large version with metadata in an overlay

**Independent Test**: Search for something, click a thumbnail → large photo + caption/scene/tags/score displayed in overlay.

### Implementation

- [X] T013 [P] [US3] Add photo preview overlay HTML to `index.html`: modal with image, caption, scene, tags, score [FR-007]
- [X] T014 [P] [US3] Add overlay styles to `style.css`: backdrop, centered modal, image + metadata [FR-007]
- [X] T015 [US3] Implement photo preview logic in `app.js`: click thumbnail → overlay, Escape/outside/button close [FR-007]

**Checkpoint**: All user stories functional

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Error handling, edge cases, and final touches

- [X] T016 Implement startup database check in `src/albumind/web/server.py`: on startup, verify db exists; log warning if not [FR-010]
- [X] T017 Add HTML sanitization in `app.js`: escapeHtml() used for all user input and search results [FR-011]
- [X] T018 Add loading states to `app.js`: spinner, disabled button, error state with retry [US1 edge cases]
- [X] T019 Create `tests/test_web.py` with FastAPI TestClient: 7 tests covering health, search, empty query, no results, limit, stats, main page [FR-001 through FR-011]
- [X] T020 Add example search suggestions to `index.html`: clickable examples "海滩 • 日落 • 夜景 • 跑步 • 猫 • 美食" [UX polish]
- [X] T021 Final README updates in `README.md`: add web UI section with setup and usage instructions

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
