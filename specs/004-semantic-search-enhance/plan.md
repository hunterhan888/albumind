# Implementation Plan: 语义搜索增强 (Semantic Search Enhance)

**Branch**: `004-semantic-search-enhance` | **Date**: 2026-06-08 | **Spec**: [specs/004-semantic-search-enhance/spec.md](specs/004-semantic-search-enhance/spec.md)

**Input**: Feature specification from `specs/004-semantic-search-enhance/spec.md`

> **2026-06-08 更新**: US2（语义向量搜索）因 CLIP 环境依赖问题已取消。当前范围仅为照片画廊 + 搜索结果显示增强。

## Summary

Add a paginated photo gallery to the Web UI home page and enhance search results with match explanation labels. No new dependencies beyond existing Phase 3 stack.

## Technical Context

**Language/Version**: Python 3.10+ (same as Phase 1-3)

**Primary Dependencies**:
- FastAPI + uvicorn (from Phase 3)
- sqlite3 (stdlib, for paginated queries)

**Storage**: Reuses existing `photos` table. No new tables or columns.

**Testing**: pytest + FastAPI TestClient

**Target Platform**: Linux (WSL2), macOS

**Performance Goals**:
- Gallery first page: <500ms for 20 photos
- Pagination fetch: <200ms per additional page

**Constraints**:
- Must not modify existing search or CLI functionality
- Gallery must work with existing database (no migrations needed)

**Scale/Scope**: 45 indexed photos now, pagination supports any number.

## Constitution Check

| Principle | Assessment |
|-----------|------------|
| I. 搜索时省钱 | ✅ Gallery doesn't affect search. No LLM/vector cost. |
| V. 隐私优先 | ✅ All data local. No new external dependencies. |

**Gate status**: ✅ PASS

## Project Structure

No new directories. Modifies existing files:

```text
src/albumind/web/
├── server.py        # UPDATE: add /api/photos pagination endpoint
└── static/
    ├── index.html   # UPDATE: add gallery section below search
    ├── style.css    # UPDATE: gallery grid, pagination styles
    └── app.js       # UPDATE: gallery load, pagination, match labels
```

**Structure Decision**: Same as Phase 3. Gallery is an enhancement to the existing Web UI.

## Complexity Tracking

> No violations.
