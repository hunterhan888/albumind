---
description: "Task list for 标注管道 (Index Pipeline)"
---

# Tasks: 标注管道 (Index Pipeline)

**Input**: Design documents from `specs/001-index-pipeline/`

**Prerequisites**: plan.md (required), spec.md (required), research.md, data-model.md, contracts/

**Tests**: Not explicitly requested in the spec. Test files listed in the project structure are optional until TDD approach is requested.

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story?] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (e.g., US1, US2, US3)
- Include exact file paths in descriptions

## Path Conventions

- **Single project**: `src/`, `tests/` at repository root
- All paths shown below assume single project layout

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Project initialization and basic structure

- [ ] T001 Create project root directory `albumind/` with `src/` and `tests/` subdirectories
- [ ] T002 [P] Create `pyproject.toml` with project metadata and dependencies (click, pillow, piexif, open-clip-torch, httpx, pydantic, structlog)
- [ ] T003 [P] Create `src/__init__.py` and `tests/__init__.py` package markers
- [ ] T004 Create basic `README.md` with project description and setup instructions

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core infrastructure that MUST be complete before ANY user story can be implemented

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

- [ ] T005 Create `src/models.py` with Pydantic models: Photo, Annotation, IndexingSession, ProcessingResult (per data-model.md field definitions)
- [ ] T006 [P] Create `src/config.py` with configuration management: TOML config file loading, env var substitution, CLI override support (per contracts/README.md config contract)
- [ ] T007 Create `src/storage.py` with SQLite database initialization: DDL for `photos` and `sessions` tables, unique index on file_hash, indexes on processing_state and file_path (per data-model.md DDL)

**Checkpoint**: Foundation ready — user story implementation can now begin in parallel

---

## Phase 3: User Story 1 - Initialize and Configure Indexing Session (Priority: P1) 🎯 MVP

**Goal**: User can configure the pipeline (input directory, LLM provider, output database) and start a dry-run scan without any LLM calls

**Independent Test**: Run `albumind index --dry-run test_photos/` and verify it lists all photos with file path, format, size, and EXIF preview. No database created.

### Implementation for User Story 1

- [ ] T008 [P] [US1] Create `src/scanner.py` with recursive directory scanner: discover all supported image files (JPEG, PNG, WebP, HEIC), compute SHA-256 hash, detect file format and size
- [ ] T009 [P] [US1] Create `src/exif.py` with EXIF extraction: extract taken_at, gps_lat, gps_lng, camera_model using Pillow + piexif; handle missing EXIF gracefully
- [ ] T010 [US1] Create `src/main.py` with CLI entry point using click: implement `albumind index` command with --db, --provider, --model, --dry-run options (per contracts/README.md CLI contract); wire scanner + EXIF for dry-run mode
- [ ] T011 [US1] Implement `albumind status` command in `src/main.py`: read database and show indexing stats per contracts/README.md

**Checkpoint**: At this point, User Story 1 should be fully functional and testable independently

---

## Phase 4: User Story 2 - Batch Index Photos with Structured Metadata (Priority: P1)

**Goal**: Full indexing pipeline: scan → EXIF → LLM annotation → CLIP embedding → SQLite storage

**Independent Test**: Run `albumind index --db test_index.db test_photos/` against a test set of 10 diverse photos. Verify the database contains 10 rows with all annotation fields non-null and valid CLIP embeddings.

### Implementation for User Story 2

- [ ] T012 [P] [US2] Create `src/annotator.py` with Annotator Protocol interface, Annotation Pydantic model, and AnnotationError exception (per contracts/README.md Annotator Protocol)
- [ ] T013 [P] [US2] Create `src/annotator/providers/__init__.py` package marker
- [ ] T014 [P] [US2] Implement KimiProvider in `src/annotator/providers/kimi.py`: API-agnostic wrapper for Moonshot's OpenAI-compatible API, structured JSON response parsing, retry with exponential backoff
- [ ] T015 [P] [US2] Implement MiniMaxProvider in `src/annotator/providers/minimax.py`: same interface, for MiniMax's OpenAI-compatible API
- [ ] T016 [P] [US2] Create `src/embedding.py` with CLIP embedding generation: load ViT-B-32 model via open_clip, generate 512-dim float32 embedding for each photo, serialize as raw bytes
- [ ] T017 [US2] Implement storage write methods in `src/storage.py`: `save_photo(photo)` to insert/update photos table, `save_session(session)` for sessions table, JSON field serialization
- [ ] T018 [US2] Wire full pipeline in `src/main.py`: connect scanner → EXIF → annotation → embedding → storage flow; implement `--batch-size` option with ThreadPoolExecutor concurrency

**Checkpoint**: At this point, User Stories 1 AND 2 should both work independently

---

## Phase 5: User Story 3 - Resume Interrupted Indexing Session (Priority: P2)

**Goal**: Interrupt and resume the indexing pipeline without re-processing already-indexed photos; auto-detect new/changed photos on re-run

**Independent Test**: Start indexing on 100 photos, interrupt after 20, verify state markers, resume and confirm only 80 new photos processed. Add new photos to directory, re-run and confirm only new files annotated.

### Implementation for User Story 3

- [ ] T019 [P] [US3] Implement checkpoint tracking in `src/storage.py`: `get_pending_photos()` query filtered by processing_state, `update_state(photo_id, state)` for atomic state transitions (pending → processing → done/failed/stale)
- [ ] T020 [P] [US3] Implement incremental scan logic in `src/scanner.py`: compare filesystem scan results against database by file_hash; mark new files as pending, changed files as pending (re-annotate), missing files as stale
- [ ] T021 [US3] Wire resume/incremental logic in `src/main.py`: on startup, run incremental scan first to determine work set, then process only pending photos; update session tracking

**Checkpoint**: At this point, User Stories 1, 2, AND 3 should all work independently

---

## Phase 6: User Story 4 - View Indexing Progress and Summary (Priority: P3)

**Goal**: Real-time progress display and final summary report

**Independent Test**: Run pipeline on 50 photos and observe live "12/50 processed, estimated 3m remaining" updates. Verify final summary shows accurate counts.

### Implementation for User Story 4

- [ ] T022 [P] [US4] Implement progress display utility in `src/main.py` or separate `src/progress.py`: real-time progress bar with photos processed/total, elapsed time, estimated remaining; use structlog for structured logging
- [ ] T023 [US4] Implement final summary output in `src/main.py`: display succeeded, failed, skipped counts and total duration after pipeline completes; format per contracts/README.md CLI output spec

**Checkpoint**: All user stories should now be independently functional

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Improvements that affect multiple user stories

- [ ] T024 [P] Create `test_photos/` directory with 10-20 diverse test photos (indoor, outdoor, people, objects, landscape)
- [ ] T025 Implement error handling improvements: comprehensive logging, user-friendly error messages for all failure modes (corrupted files, network errors, API auth failures, empty directories)
- [ ] T026 Final README updates: installation, configuration, CLI usage examples, quickstart reference
- [ ] T027 Code cleanup: consistent error handling patterns, docstrings on all public functions, type annotations

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies — can start immediately
- **Foundational (Phase 2)**: Depends on Setup completion — BLOCKS all user stories
- **User Stories (Phase 3+)**: All depend on Foundational phase completion
  - User stories within a phase can proceed in parallel (if staffed) or sequentially
- **Polish (Phase 7)**: Depends on all desired user stories being complete

### User Story Dependencies

- **User Story 1 (P1)**: Can start after Foundational (Phase 2) — No dependencies on other stories
- **User Story 2 (P1)**: Can start after Foundational (Phase 2) — Requires scanner (US1) and CLI entry point (US1) for integration testing
- **User Story 3 (P2)**: Depends on US2 (pipeline must be working to have something to resume)
- **User Story 4 (P3)**: Depends on US2 (progress during actual indexing) and US3 (summary after resume)

### Within Each User Story

- Models before services
- Libraries/modules before integration wiring
- Provider implementations before pipeline wiring
- Story complete before moving to next priority

### Parallel Opportunities

- T002/T003 can run in parallel (Setup)
- T005/T006 can run in parallel (Foundational)
- T008/T009 can run in parallel (US1 — scanner and EXIF are independent)
- T012-T016 can all run in parallel (US2 — annotator interface, providers, embedding are independent)
- T019/T020 can run in parallel (US3 — storage checkpoint and scanner incremental are independent)
- T022 (US4) is independent within its phase

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup
2. Complete Phase 2: Foundational (CRITICAL — blocks all stories)
3. Complete Phase 3: User Story 1
4. **STOP and VALIDATE**: Run `albumind index --dry-run test_photos/` and `albumind status`
5. Deploy/demo if ready (CLI shows scan results — validates file discovery works)

### Incremental Delivery

1. Complete Setup + Foundational → Foundation ready
2. Add User Story 1 → Dry-run works, status works → MVP!
3. Add User Story 2 → Full indexing works → Core pipeline validated
4. Add User Story 3 → Resume and incremental indexing → Production-ready
5. Add User Story 4 → Progress/summary → Polished UX
6. Phase 7: Polish → Documentation and test assets

### Parallel Team Strategy

With multiple developers:

1. Team completes Setup + Foundational together
2. Once Foundational is done:
   - Developer A: US1 (scanner, EXIF, CLI)
   - Developer B: US2 (annotator, embedding, storage)
3. After US1+US2 merge:
   - Developer A: US3 (resume, incremental)
   - Developer B: US4 (progress, summary)
4. Polish phase: anyone available
