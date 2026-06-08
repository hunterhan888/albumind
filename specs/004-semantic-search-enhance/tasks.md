---
description: "Task list for 语义搜索增强"
---

# Tasks: 语义搜索增强

**Input**: Design documents from `specs/004-semantic-search-enhance/`

**Prerequisites**: plan.md (required), spec.md (required), research.md, contracts/

**Organization**: Tasks are grouped by user story.

**范围**: 照片画廊（US1 P1）+ 搜索结果显示增强（US3 P2）。US2（语义向量搜索）因 CLIP 环境问题已取消。

## Format: `[ID] [P?] [Story?] Description`

- **[P]**: Can run in parallel
- **[Story]**: User story label (e.g., US1, US3)
- Include exact file paths

---

## Phase 1: Foundational (Blocking Prerequisites)

**Purpose**: Gallery API endpoint — MUST exist before frontend gallery can work

**⚠️ CRITICAL**: No gallery works without this API

- [X] T001 Create `GET /api/photos` endpoint in `src/albumind/web/server.py`: paginated API with page/page_size; returns photos ordered by id DESC [FR-002]
- [X] T002 Test gallery API: page 1 returns 5 photos, page 2 returns next set, page 999 returns 0 [FR-002]

**Checkpoint**: Gallery API works

---

## Phase 2: User Story 1 — Photo Gallery with Pagination (Priority: P1) 🎯 MVP

**Goal**: Home page shows all indexed photos as a paginated gallery below the search box

**Independent Test**: Open web page → first 20 photos shown. Click "加载更多" → next 20 load. No page reload.

### Implementation

- [X] T003 [US1] Update `src/albumind/web/static/index.html`: add gallery section with grid, empty state, loading, load-more button [FR-001]
- [X] T004 [P] [US1] Update `src/albumind/web/static/app.js`: gallery load, pagination, toggle with search results [FR-001, FR-003]
- [X] T005 [P] [US1] Update `src/albumind/web/static/style.css`: gallery grid, load-more button, loading states [FR-001]

**Checkpoint**: Gallery displays, pagination works

---

## Phase 3: User Story 3 — Search Result Display Enhancement (Priority: P2)

**Goal**: Each search result shows why it matched (keywords that triggered the match)

**Independent Test**: Search for "花" → each result shows "文本匹配: 花"

### Implementation

- [X] T006 [P] [US3] Add `matched_fields` to search API response in `src/albumind/web/server.py`: include per-result explanation [FR-004]
- [X] T007 [US3] Update `src/albumind/web/static/app.js` and `index.html`: display match labels on each result card [FR-004]

**Checkpoint**: Search results show match reasons

---

## Phase 4: Polish & Cross-Cutting Concerns

- [X] T008 Gallery empty state: when total === 0, show "暂无照片，请先运行 albumind index" [Edge Cases]
- [X] T009 Gallery loading state: show spinner during gallery load and pagination fetch
- [X] T010 Gallery error state: if API fails, show error with retry button
- [X] T011 Create `tests/test_web.py` gallery tests: 3 new tests for pagination, bounds, empty db [20/20 ✅]
- [X] T012 Update `README.md` with gallery feature

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (API)**: No dependencies
- **Phase 2 (US1 Gallery)**: Depends on Phase 1 — MVP
- **Phase 3 (US3 Display)**: Depends on Phase 2 (uses same templates)
- **Phase 4 (Polish)**: Depends on Phase 2

### Parallel Opportunities

- T004/T005 (JS + CSS for gallery)
- T006/T007 (API + frontend for match labels)
- T008/T009/T010/T011/T012 (polish tasks)

---

## Implementation Strategy

### MVP (Gallery Only)

1. Phase 1: Gallery API
2. Phase 2: Gallery frontend
3. **STOP and VALIDATE**: Open browser → see photos → click "加载更多"
4. Demo-ready!

### Incremental Delivery

1. Gallery (MVP) → browse all photos immediately
2. Match labels → search results show why
3. Polish → edge cases, loading, tests
