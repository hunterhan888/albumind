# Implementation Plan: DeepSeek LLM Search & Enhanced Annotation

**Branch**: `005-deepseek-llm-search` | **Date**: 2026-06-08 | **Spec**: [specs/005-deepseek-llm-search/spec.md](spec.md)

**Input**: Feature specification from `spec.md`

## Summary

Improve search accuracy via two orthogonal approaches:
1. **Enhanced annotation prompt**: Update the Qwen system prompt during indexing to generate more natural, human-centric, and detailed photo descriptions.
2. **DeepSeek V4 Flash semantic search**: Add an opt-in toggle on the web UI that, when enabled, sends the search query plus all photo metadata to DeepSeek V4 Flash for AI-powered semantic ranking.

## Technical Context

**Language/Version**: Python 3.10+ (same as existing project)

**Primary Dependencies**:
- `httpx` (already in project, for DeepSeek API calls via `https://api.deepseek.com`)
- Existing stack: FastAPI, SQLite, click, pydantic

**Storage**: Existing SQLite `photos` table. No new tables or schema changes.

**Testing**: pytest + FastAPI TestClient (existing). New tests for:
- `/api/search/llm` endpoint (mock DeepSeek API)
- UI toggle interaction (playwright or manual browser test)
- Annotator prompt rendering

**Target Platform**: Linux (WSL2), macOS — same as existing project

**Project Type**: Web application (Python backend + static JS frontend)

**Performance Goals**:
- DeepSeek search for ≤200 photos: <10s total (API round-trip)
- Text search unchanged (should remain <100ms)
- Annotation re-indexing: same speed as before (prompt change only, no structural change)

**Constraints**:
- DeepSeek API call via `https://api.deepseek.com/chat/completions` with OpenAI-compatible format
- DeepSeek API call must be a single request-response (no streaming, no agent loop)
- Privacy: only text metadata sent, NOT images
- Toggle must reset to OFF on page reload
- Cost: each DeepSeek search ~$0.0008 for 200 photos

**Scale/Scope**: 45 indexed photos now, supports up to 500+ (fits within DeepSeek context window)

## Constitution Check

| Principle | Assessment | Status |
|-----------|------------|--------|
| I. 索引时烧钱，搜索时省钱 | Enhanced prompt costs during indexing (one-time). DeepSeek search opt-in via toggle, default OFF. Text search remains LLM-free. | ✅ PASS |
| II. 结构化标注 | Enhanced prompt produces better structured metadata. No schema changes. | ✅ PASS |
| III. 两级过滤 | DeepSeek search replaces Level 2 (CLIP vector) with LLM semantic ranking. Toggle gates the expensive path. | ✅ PASS |
| IV. Agent 不用于搜索 | DeepSeek search is a single API call, not an agent loop. | ✅ PASS |
| V. 隐私优先 | Only text metadata sent to API. Toggle tooltip informs user. | ✅ PASS |

**Gate status**: ✅ PASS

## Project Structure

```text
specs/005-deepseek-llm-search/
├── plan.md              # This file
├── research.md          # Phase 0 — technology research
├── data-model.md        # Phase 1 — new data types
├── quickstart.md        # Phase 1 — validation guide
├── contracts/           # Phase 1 — API contract
└── tasks.md             # Phase 2 (separate command)

src/albumind/
├── annotator/
│   └── providers/
│       └── qwen.py       # UPDATE: enhanced annotation prompt
├── config.py             # UPDATE: add SearchConfig
├── search.py             # UPDATE: add DeepSeek search method
└── web/
    ├── server.py         # UPDATE: add /api/search/llm endpoint
    └── static/
        ├── index.html    # UPDATE: add toggle switch
        ├── app.js        # UPDATE: toggle logic, result display
        └── style.css     # UPDATE: toggle + result badge styles
```

**Structure Decision**: Single-project layout (no monorepo split). All new code integrates into existing `src/albumind/` modules. No new directories.

## Complexity Tracking

No violations. All approaches are straightforward extensions of existing patterns.

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| — | — | — |
