---
description: "Task list for 搜索 CLI (Search CLI)"
---

# Tasks: 搜索 CLI (Search CLI)

**Input**: Design documents from `specs/002-search-cli/`

**Prerequisites**: plan.md (required), spec.md (required), research.md, data-model.md, contracts/

**Tests**: Not explicitly requested in the spec. Test files listed are optional until TDD approach is requested.

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story?] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (e.g., US1, US2, US3)
- Include exact file paths in descriptions

## Path Conventions

- All paths relative to repository root: `src/albumind/`, `tests/`

---

## Phase 1: Setup (Minimal — extends Phase 1 codebase)

**Purpose**: Add any missing dependencies and prepare existing code for search

- [ ] T001 Add `numpy>=1.24` to `pyproject.toml` dependencies list

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: FTS5 virtual table creation and sync triggers — MUST be complete before ANY search works

**⚠️ CRITICAL**: No search can run until FTS5 table exists and is synced

- [ ] T002 Create FTS5 virtual table `photos_fts` in `src/albumind/storage.py`: add method `ensure_fts()` to create the FTS5 table with triggers (INSERT/UPDATE/DELETE sync) per data-model.md DDL; call `ensure_fts()` at end of `initialize()`
- [ ] T003 Backfill existing photos into FTS5: add `backfill_fts()` method in `src/albumind/storage.py` that inserts all existing `photos` rows into `photos_fts`

**Checkpoint**: FTS5 table ready — search can now be built on top

---

## Phase 3: User Story 1 + 3 — Text Search & Terminal Display (Priority: P1) 🎯 MVP

**Goal**: User types a natural language query, gets FTS5 search results displayed in terminal, and can open a photo by number

**Combined rationale**: Search without display is useless, display without search is empty. These two stories together form the MVP.

**Independent Test**: Run `albumind search "beach" --db test.db` against a database with known annotations and verify formatted results are shown with filename, caption, scene, tags, and score. Verify opening photo by number works.

### Implementation

- [ ] T004 Create `src/albumind/search.py` with `SearchEngine` class: `__init__(db_path)`, `_sanitize_query(query)` to strip/truncate, `_fts_search(query, limit)` method that runs FTS5 MATCH against `photos_fts` and returns results with BM25 scores [FR-001, FR-002, FR-003, FR-004]
- [ ] T005 Implement `SearchEngine.search(query, limit=50, threshold=3)` with two-stage logic: always run FTS5 text search first, return results if count >= threshold [FR-005, FR-006]
- [ ] T006 Implement `SearchEngine.open_photo(file_path)` method: detect platform and call `xdg-open`/`open`/`start` to open the photo with system viewer [FR-008]
- [ ] T007 Add `albumind search` CLI command in `src/albumind/main.py`: implement `search` click command with `--db`, `--limit`, `--threshold`, `--vector`, `--llm` options; format output as tabular results with filename, caption, scene, tags, score [FR-007, FR-009]
- [ ] T008 Implement interactive result selection in `src/albumind/main.py`: after displaying results, prompt for photo number to open; handle invalid input, 0 to exit [FR-008]
- [ ] T009 Implement empty/no-results handling in `src/albumind/main.py`: display "No photos found" with suggestions; handle missing database with clear error message [FR-009]
- [ ] T010 Implement graceful CLIP-unavailable fallback in `src/albumind/search.py`: detect missing open_clip/torch and set a flag so the CLI shows a warning but still performs text-only search [FR-012]

**Checkpoint**: Text search MVP complete — user can search and open photos

---

## Phase 4: User Story 2 — Vector/Semantic Search (Priority: P1)

**Goal**: Vague/emotional queries (e.g., "看起来很累") trigger CLIP vector search when text search finds too few results

**Independent Test**: Run `albumind search --vector "看起来很累" --db test.db` and verify vector similarity results are returned. Run without `--vector` and verify vector search triggers automatically when text results < threshold.

### Implementation

- [ ] T011 Add `embed_query(query: str) -> bytes` function to `src/albumind/embedding.py`: use open_clip text encoder to generate a 512-dim float32 embedding from the query text [FR-005]
- [ ] T012 Implement vector similarity search in `src/albumind/search.py`: `_vector_search(query_embedding, candidate_photos)` method that loads embeddings from DB, computes cosine similarity via numpy, and returns reranked results [FR-005, FR-006]
- [ ] T013 Wire two-stage search in `src/albumind/search.py`: update `search()` method so that when FTS5 results < threshold, it calls `embed_query()` + `_vector_search()` on the candidate set (or full corpus if text found nothing); normalize combined scores to 0-100% [FR-005, FR-006]

**Checkpoint**: Full two-stage search working — text for exact, vector for vague

---

## Phase 5: User Story 4 — LLM-Assisted Search (Priority: P3)

**Goal**: After 2 consecutive unsatisfactory searches, user can opt-in to LLM-assisted query reinterpretation

**Independent Test**: Run two searches with no good results, then `albumind search --llm "some vague query" --db test.db` and verify LLM is called and results are marked as "LLM-assisted".

### Implementation

- [ ] T014 Implement LLM fallback search in `src/albumind/search.py`: `_llm_assisted_search(query)` method that uses the Phase 1 QwenProvider to reinterpret the query into better search keywords, logs the LLM usage, then re-runs FTS5 search with the LLM-generated keywords [FR-010]
- [ ] T015 Wire LLM fallback in `src/albumind/main.py` and `search.py`: implement `--llm` flag; add LLM usage logging per Principle IV; display "LLM-assisted" label in results when triggered [FR-010]

**Checkpoint**: All 4 user stories functional

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Edge cases, performance, and code quality

- [ ] T016 [P] Add test photos with known annotations to `test_photos/` for search validation: ensure at least 5-10 photos have meaningful caption_short, caption_long, tags, and scene values for deterministic search testing
- [ ] T017 Implement edge case handling: empty query (show help), special characters (strip), extremely long queries (truncate to 200 chars) in `src/albumind/search.py` [spec Edge Cases]
- [ ] T018 Create `tests/test_search.py` with unit tests for SearchEngine: test FTS5 matching, test empty query, test no-results, test threshold logic, test query sanitization [FR-001 through FR-012]
- [ ] T019 Performance optimization: add timing instrumentation to `SearchEngine.search()` to log search duration; verify SC-001 (<500ms text, <3s vector) targets
- [ ] T020 Final documentation updates: update `README.md` with search command examples, update `--help` text for both commands

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies — minimal change
- **Foundational (Phase 2)**: Depends on Setup — BLOCKS all search
- **Phase 3 (US1+US3)**: Depends on Foundational — core search MVP
- **Phase 4 (US2)**: Depends on Phase 3 (vector extends text search engine)
- **Phase 5 (US4)**: Depends on Phase 4 (LLM fallback extends search engine)
- **Phase 6 (Polish)**: Depends on all desired phases complete

### Parallel Opportunities

- T002/T003 can run in parallel (FTS5 creation triggers independent tasks)
- T004/T005 can run in parallel (SearchEngine core methods)
- T007/T008/T009 can run in parallel (CLI display, interaction, error handling)
- T011/T012 can run in parallel (embedding function + vector search logic)
- T016/T017/T018 can run in parallel (test assets, edge cases, tests)

---

## Implementation Strategy

### MVP First (Text Search Only)

1. Phase 1: Setup (add numpy)
2. Phase 2: Foundational (FTS5 table)
3. Phase 3: Text search + CLI display
4. **STOP and VALIDATE**: Run `albumind search "beach" --db albumind.db`
5. Deploy/demo if ready — text search works!

### Incremental Delivery

1. Text search + CLI (MVP) → validates core search hypothesis
2. Vector search → handles fuzzy queries (15% use case)
3. LLM fallback → handles edge cases (<5% use case)
4. Polish → edge cases, tests, performance
