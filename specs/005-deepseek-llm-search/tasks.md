---
description: "Task list for 005-deepseek-llm-search"
---

# Tasks: DeepSeek LLM Search & Enhanced Annotation

**Input**: Feature specification from `specs/005-deepseek-llm-search/spec.md`

**Prerequisites**: plan.md (required), spec.md (required), research.md, contracts/, data-model.md

**Organization**: Tasks are grouped by user story.

## Phase 1: Foundational (Blocking Prerequisites)

**Purpose**: Config model + API plumbing — MUST exist before US2 can work

**⚠️ CRITICAL**: No DeepSeek search works without SearchConfig in config.py

- [ ] T001 Add `SearchConfig` to `src/albumind/config.py`: `deepseek_api_key`, `deepseek_model` fields, integrate into `AppConfig`, add `[search]` section parsing in `load_config()`
- [ ] T002 [P] Add `deepseek_api_key` environment variable fallback (`DEEPSEEK_API_KEY`) in config resolution, matching existing `_resolve_provider_api_key` pattern

**Checkpoint**: `load_config().search.deepseek_api_key` returns configured value

---

## Phase 2: User Story 1 — Enhanced Annotation Prompt (Priority: P1)

**Goal**: Improve Qwen annotation prompt to generate more natural, human-centric photo descriptions

**Independent Test**: Compare old vs new annotations after re-indexing — new captions should include human-centric descriptions (age, appearance, activity) rather than just objects

### Implementation

- [ ] T003 [US1] Update annotation prompt in `src/albumind/annotator/providers/qwen.py`: add instructions for human-centric descriptions (age, appearance, expression, activity, natural language terms like "帅哥", "老人", "小孩")
- [ ] T004 [P] [US1] Add `indexing_prompt_template` config field to `IndexingConfig` in `src/albumind/config.py`, defaulting to the improved prompt, allowing user customization via `albumind.toml`
- [ ] T005 [US1] Wire the configurable prompt into `QwenProvider.annotate()` in `src/albumind/annotator/providers/qwen.py`: load prompt from config or use hardcoded default
- [ ] T006 [US1] Re-index test_photos/ with improved prompt (`albumind index --force`), then run comparison:
  - Compare old vs new annotations (capture old from git or backup)
  - Measure: word count, tag count, specificity (check if tags include human terms like "男子"/"老人"/"小孩")
  - Report pass/fail: ≥80% of photos show improvement in at least 2 of 3 metrics

**Checkpoint**: Re-indexed photos show more natural, human-centric descriptions

---

## Phase 3: User Story 2 — DeepSeek Semantic Search Backend (Priority: P2)

**Goal**: `/api/search/llm` endpoint that sends photo metadata to DeepSeek V4 Flash for semantic ranking

**Independent Test**: Call `/api/search/llm?q=帅哥` → returns ranked photos of people with relevance scores and explanations

### Implementation

- [ ] T007 [US2] Add `DeepSeekLLMSearchResult` dataclass or response model (photo_id, file_path, file_name, caption_short, relevance_score, explanation) — can be in `src/albumind/search.py` or a new model file
- [ ] T008 [US2] Implement `SearchEngine.deepseek_search()` method in `src/albumind/search.py`:
  - Load all photos' metadata (caption_short truncated to 100 chars, caption_long to 200 chars, tags limited to 8, scene, main_subjects, activities, people_count)
  - Build the DeepSeek prompt per contract spec
  - Call DeepSeek V4 Flash directly via `https://api.deepseek.com/chat/completions` (OpenAI-compatible format, use httpx directly)
  - Parse JSON response into `DeepSeekLLMSearchResult` list
  - Sort by relevance_score descending
  - Handle API errors gracefully (return empty list on failure)
- [ ] T009 [US2] Create `/api/search/llm` POST endpoint in `src/albumind/web/server.py`:
  - Accept `q` and `limit` parameters
  - Return 501 if API key not configured
  - Call `SearchEngine.deepseek_search()`
  - Fall back to text search on API failure (log error, return text results)
  - Return response matching the contract format
- [ ] T010 [P] [US2] Write unit tests for `SearchEngine.deepseek_search()` in `tests/test_search.py`:
  - Mock httpx to return fake DeepSeek response
  - Test with populated DB
  - Test with empty DB
  - Test API failure fallback
- [ ] T011 [US2] Write unit tests for `/api/search/llm` endpoint in `tests/test_web.py`:
  - Mock SearchEngine.deepseek_search
  - Test missing API key returns 501
  - Test successful search returns correct format
  - Test API failure falls back to text search

**Checkpoint**: Backend returns ranked DeepSeek search results. Tests pass.

---

## Phase 4: User Story 2 — DeepSeek Search Frontend Toggle (Priority: P2)

**Goal**: Web UI toggle switch to enable/disable DeepSeek search mode

**Independent Test**: Open browser → toggle ON → search → see results with explanations and "DeepSeek AI" badge

### Implementation

- [ ] T012 [US2] Add toggle switch HTML to `src/albumind/web/static/index.html`:
  - Toggle element below search box, labeled "DeepSeek AI搜索"
  - Hidden by default (shown only when `search_available` flag is true)
- [ ] T013 [P] [US2] Add toggle CSS to `src/albumind/web/static/style.css`:
  - Styled toggle switch (iOS-style toggle or clean checkbox-as-toggle)
  - Active state color change (blue/ accent color)
  - Disabled state (grayed out when API key missing)
  - Tooltip for disabled state
- [ ] T014 [US2] Implement toggle + search logic in `src/albumind/web/static/app.js`:
  - Toggle default OFF, resets on page reload
  - When ON: search button calls `/api/search/llm` instead of `/api/search`
  - Show "DeepSeek AI" active indicator on toggle
  - Render LLM results in same card layout but with explanation snippet + relevance score
  - Show error banner if LLM search fails (fall back to text search)
  - Disable toggle + show tooltip when API not configured (check `/api/search-llm-status` or detect via 501)
- [ ] T015 [P] [US2] Add `/api/search-llm-status` GET endpoint in `src/albumind/web/server.py`: returns `{"available": true/false}` based on whether DeepSeek API key is configured (frontend uses this to show/hide toggle)

**Checkpoint**: Toggle works end-to-end: ON → DeepSeek search → results with explanations

---

## Phase 5: User Story 3 — Search Result Explanation Display (Priority: P3)

**Goal**: Result cards show why each photo matched (explanation text from DeepSeek)

**Independent Test**: Search with toggle ON → each result card has a visible explanation like "包含人物: 中年男性"

**Note**: The explanation data already comes from DeepSeek API response (implemented in T008). This phase is purely frontend display.

### Implementation

- [ ] T016 [US3] Update result card rendering in `src/albumind/web/static/app.js`:
  - When `search_type === "llm"`, display explanation snippet below caption
  - Replace score percentage badge with "DeepSeek AI" badge
  - Show the relevance score as a subtle indicator
- [ ] T017 [P] [US3] Add CSS for explanation text and DeepSeek AI badge in `src/albumind/web/static/style.css`:
  - Styled explanation text (small, muted color, italic preferred)
  - "DeepSeek AI" badge styling

**Checkpoint**: Search results with toggle ON show explanations + badge

---

## Phase 6: Polish & Cross-Cutting Concerns

- [ ] T018 Add `albumind.toml` example showing `[search]` section with `deepseek_api_key` and `deepseek_model` in `README.md` or `albumind.toml.example`
- [ ] T019 Verify all existing 20 unit tests still pass after changes
- [ ] T020 Handle empty database edge case: `/api/search/llm` with no photos returns empty results gracefully (already covered by T008's error handling)
- [ ] T021 Handle DeepSeek API rate limiting (429): log warning, return fallback text results with "搜索太频繁，请稍后再试" notice
- [ ] T022 Add SC3 performance benchmark test in `tests/test_search.py`: mock DeepSeek API, call search with 200 mock photos, assert <10s response

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Config)**: No dependencies
- **Phase 2 (US1 Prompt)**: No dependencies on other phases — fully parallel
- **Phase 3 (US2 Backend)**: Depends on Phase 1 (SearchConfig)
- **Phase 4 (US2 Frontend)**: Depends on Phase 3 (API endpoint)
- **Phase 5 (US3 Display)**: Depends on Phase 3 (DeepSeek response already includes explanations)  
- **Phase 6 (Polish)**: Depends on Phase 1, 3, 4

### Parallel Opportunities

- Phase 1 + Phase 2 can run in parallel (config and prompt are independent)
- T010 (test) can run in parallel with T007-T009 (implementation)
- T013 (CSS) can run in parallel with T014 (JS)
- Phase 5 is mostly just CSS + minor JS, can run in parallel with Phase 4

---

## Implementation Strategy

### MVP (DeepSeek Search First)

1. Phase 1: Config
2. Phase 3: Backend endpoint (can test via curl/httpx)
3. **STOP and VALIDATE**: Call `/api/search/llm?q=帅哥` → verify results
4. Phase 4: Frontend toggle
5. **DEMO-READY**: Toggle ON → search → see AI results

### Incremental Delivery

1. DeepSeek search backend (testable via API)
2. Frontend toggle (usable by real users)
3. Explanation display (understanding why)
4. Enhanced prompt (better base annotations for everyone)
