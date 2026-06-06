# Implementation Plan: 标注管道 (Index Pipeline)

**Branch**: `001-index-pipeline` | **Date**: 2026-06-05 | **Spec**: [specs/001-index-pipeline/spec.md](specs/001-index-pipeline/spec.md)

**Input**: Feature specification from `specs/001-index-pipeline/spec.md`

**Note**: This template is filled in by the `/speckit-plan` command.

**Refinement (2026-06-06)**:
- GPS fallback for EXIF-less photos → NULL (not LLM-estimated), aligned with data-model.md
- FR-008 progress output: basic "3/10 processed" in MVP; full progress bar with ETA deferred to US4 (P3)

## Summary

Build the image indexing pipeline for Albumind: scan a photo directory, extract
EXIF metadata, call a multimodal LLM (via API-agnostic abstraction) to generate
structured annotations, compute CLIP embeddings, and store everything in SQLite.
Dev/test scope: ~100 photos, default LLM provider is Qwen (DashScope,
qwen3-vl-plus) for best-in-class Chinese multimodal capability at low cost;
Kimi and MiniMax available as alternatives.

## Technical Context

**Language/Version**: Python 3.11+

**Primary Dependencies**:
- Pillow / piexif (EXIF extraction from images)
- open_clip (CLIP embeddings via ViT-B-32)
- httpx + provider SDK wrappers (API-agnostic LLM abstraction)
- SQLite3 (stdlib, storage layer)
- structlog (structured logging for progress and failures)
- click or typer (CLI framework)
- pydantic (configuration and data validation)

**Storage**: SQLite with JSON-blob embedding storage (upgradable to sqlite-vec)

**Testing**: pytest

**Target Platform**: Linux (including WSL2), macOS

**Project Type**: CLI tool

**Performance Goals**: Index 100 test photos in under 30 minutes using a
cost-effective cloud multimodal LLM API.

**Constraints**: Must support offline operation for search (Phase 2); LLM API
dependency only during indexing phase.

**Scale/Scope**: 100 test photos for Phase 1 development and validation; the
architecture must support larger libraries without redesign.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Assessment |
|-----------|------------|
| I. 索引时烧钱，搜索时省钱 | ✅ Indexing pipeline IS the upfront cost. Architecture separates index cost from search. |
| II. 结构化标注是第一优先级 | ✅ Pipeline produces structured metadata per constitution schema. |
| IV. Agent 用于索引编排 | ✅ Agent orchestrates batch indexing; no Agent in search path. |
| V. 隐私优先与功能聚焦 | ✅ Data stays local; cloud LLM for prototyping only. Qwen via DashScope used by default; LocalProvider (Ollama) available as architecture fallback per constitution requirement. |
| 技术决策: 简单优先 | ✅ Single CLI tool, no distributed architecture, no queues in v1. |
| 技术决策: 先跑通再优化 | ✅ Phase 1 explicitly builds the "run it" pipeline before optimizing. |

**Gate status**: ✅ PASS — no violations. Complexity justified by each Principle
reference above.

## Project Structure

### Documentation (this feature)

```text
specs/001-index-pipeline/
├── plan.md              # This file
├── research.md          # Phase 0 output (technical decisions)
├── data-model.md        # Phase 1 output (entities, schema, DDL)
├── quickstart.md        # Phase 1 output (validation guide)
├── contracts/           # Phase 1 output (LLM provider interface, CLI spec)
├── checklists/          # Spec quality checklist
└── tasks.md             # Phase 2 output (NOT created by /speckit-plan)
```

### Source Code (repository root)

```text
albumind/
├── src/
│   ├── __init__.py
│   ├── main.py              # CLI entry point (click/typer)
│   ├── scanner.py            # Directory scanner + file discovery
│   ├── exif.py               # EXIF extraction
│   ├── annotator.py          # LLM annotation abstraction + providers
│   ├── embedding.py          # CLIP embedding generation
│   ├── storage.py            # SQLite storage layer
│   ├── session.py            # Indexing session state + checkpoint
│   ├── models.py             # Pydantic data models
│   └── config.py             # Configuration management
│
├── tests/
│   ├── test_scanner.py
│   ├── test_exif.py
│   ├── test_annotator.py
│   ├── test_embedding.py
│   ├── test_storage.py
│   └── test_integration.py   # End-to-end indexing pipeline test
│
├── test_photos/              # Static test photo set (~10-20 photos)
├── pyproject.toml
└── README.md
```

**Structure Decision**: Single project layout (Option 1). Phase 1 is a pure CLI
tool with no web frontend. The `src/` layout separates source from project root
config files. Tests mirror source structure under `tests/`.

## Complexity Tracking

> No violations — all choices are justified by the feature requirements and
> project constitution. No Complexity Tracking required.
