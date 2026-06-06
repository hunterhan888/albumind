# Implementation Plan: 搜索 CLI (Search CLI)

**Branch**: `002-search-cli` | **Date**: 2026-06-06 | **Spec**: [specs/002-search-cli/spec.md](specs/002-search-cli/spec.md)

**Input**: Feature specification from `specs/002-search-cli/spec.md`

**Note**: This template is filled in by the `/speckit-plan` command.

## Summary

Build the natural language photo search CLI for Albumind Phase 2: take user text input, run two-stage search (SQLite FTS5 text matching → optional CLIP vector search) against the structured data produced by Phase 1, and display results in the terminal. Target: 80%+ of searches resolved by text-only in under 500ms for 1,000 photos.

## Technical Context

**Language/Version**: Python 3.10+ (same as Phase 1)

**Primary Dependencies**:
- SQLite3 + FTS5 (stdlib, built-in full-text search)
- open_clip + torch (from Phase 1, optional — text-only fallback works without)
- numpy (for vector cosine similarity calculations)
- click (from Phase 1, CLI framework)
- structlog (from Phase 1, structured logging)

**Storage**: SQLite with FTS5 virtual table (`photos_fts`) for full-text search on caption_short, caption_long, tags, scene, main_subjects. CLIP embeddings stored as BLOB in the `photos` table (from Phase 1).

**Testing**: pytest

**Target Platform**: Linux (including WSL2), macOS (same as Phase 1)

**Project Type**: CLI tool (extends Phase 1 `albumind` CLI with `search` subcommand)

**Performance Goals**:
- Text-only search: <500ms for 1,000 photos
- Combined text + vector search: <3s for 1,000 photos
- 80%+ of searches satisfied by text-only (no vector/LLM needed)

**Constraints**:
- MUST run fully offline (no network calls during search)
- MUST support graceful fallback if CLIP/torch not installed
- LLM fallback ONLY after 2 failed searches, MUST be explicitly logged

**Scale/Scope**: 1,000 indexed photos for Phase 2 testing; architecture must support 10,000+ without redesign.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Assessment |
|-----------|------------|
| I. 索引时烧钱，搜索时省钱 | ✅ Search phase is designed for zero/minimal LLM cost. 80%+ text-only target. |
| II. 结构化标注是第一优先级 | ✅ Search queries against the pre-generated structured metadata from Phase 1. No LLM annotation at search time. |
| III. 两级过滤设计 | ✅ Core architecture: Level 1 (FTS5) → Level 2 (CLIP vector on candidate set). |
| IV. Agent 用于索引编排 | ✅ No Agent in search. CLI runs pure local queries. LLM fallback is deliberate, logged, and limited (<5%). |
| V. 隐私优先与功能聚焦 | ✅ All search runs offline. No data leaves the machine. Scope limited to "describe → find". |
| 技术决策: 简单优先 | ✅ SQLite FTS5 instead of Elasticsearch, numpy instead of vector DB. |
| 技术决策: 先跑通再优化 | ✅ Phase 2 explicitly validates search algorithm before any UI work. |

**Gate status**: ✅ PASS — no violations. All principles directly addressed by the architecture below.

## Project Structure

### Documentation (this feature)

```text
specs/002-search-cli/
├── plan.md              # This file
├── research.md          # Phase 0 output (technical decisions)
├── data-model.md        # Phase 1 output (entities, schema, DDL)
├── quickstart.md        # Phase 1 output (validation guide)
├── contracts/           # Phase 1 output (CLI contract, result format)
├── checklists/          # Spec quality checklist
└── tasks.md             # Phase 2 output (NOT created by /speckit-plan)
```

### Source Code (repository root)

Search logic extends the Phase 1 codebase. No new top-level directories needed.

```text
src/albumind/
├── main.py              # CLI entry point — ADD `search` command
├── search.py            # NEW: Search engine (FTS5 + vector)
├── ...                  # Unchanged from Phase 1 (annotator/, storage/, etc.)

tests/
├── test_search.py       # NEW: Search unit tests
└── test_integration.py  # UPDATE: Add search endpoint to integration test
```

**Structure Decision**: Single project layout (same as Phase 1). Search logic lives in `src/albumind/search.py` as a new module. The CLI `search` command is added to the existing `src/albumind/main.py`.

## Complexity Tracking

> No violations — all choices are justified by the feature requirements and project constitution. No Complexity Tracking required.
