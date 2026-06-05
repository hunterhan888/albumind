<!--
Sync Impact Report:
  Version change: (new) → v1.0.0
  Modified principles: N/A (first constitution)
  Added sections: All 5 Core Principles + 2 Additional Sections + Governance
  Removed sections: N/A
  Templates requiring updates:
    - .specify/templates/plan-template.md: ✅ No changes needed (defers to constitution file)
    - .specify/templates/spec-template.md: ✅ No changes needed (generic format)
    - .specify/templates/tasks-template.md: ✅ No changes needed (generic format)
    - .specify/templates/checklist-template.md: ✅ No changes needed (generic format)
  Deferred TODOs: None
-->

# Albumind Constitution

> 让相册听懂人话。

## Core Principles

### I. 索引时烧钱，搜索时省钱

DO NOT spend LLM API money on every search request. Photos are one-time
assets — annotation cost SHOULD only happen once during indexing.

- **Index phase (LLM-heavy)**: Photo → EXIF extraction → multimodal LLM batch
  annotation → structured data → SQLite storage
- **Search phase (zero or minimal LLM)**: User input → text matching →
  structured search → results

Search cost breakdown (target):
- **80%** of searches MUST require zero LLM calls (direct structured text
  matching on caption_long + tags + scene)
- **15%** MAY use CLIP vector semantic search (e.g., "看起来累", "光线好看")
- **<5%** of complex queries MAY fall back to LLM-assisted understanding

**Rationale**: Photos are indexed once and searched many times. Front-loading
annotation cost pays off on every subsequent search. This is the core economic
model of the project.

### II. 结构化标注是第一优先级

Every photo MUST pre-generate structured metadata before search is possible.
Adhere to the album-assetizer output schema:

| Field | Type | Description |
|-------|------|-------------|
| `caption_short` | string | One-line summary |
| `caption_long` | string | Detailed description |
| `scene` | string | Scene classification (outdoor/indoor/street/...) |
| `tags` | list | Semantic tags (6-18) |
| `main_subjects` | list | Main subjects in photo |
| `activities` | list | Activities |
| `style_labels` | list | Style tags (screenshot/B&W/HDR/...) |
| `quality_flags` | list | Quality issues (blurry/overexposed/...) |
| `people_count` | int | Number of people detected |
| `taken_at` | datetime | EXIF capture time |
| `gps_lat/lng` | float | EXIF GPS coordinates |
| `embedding` | vector | CLIP embedding for semantic search |

**Rationale**: Structured data makes search fast, debuggable, and queryable
without LLMs. Unstructured blobs defeat the purpose of pre-indexing.

### III. 两级过滤设计

Search MUST use a two-stage filter strategy. Never apply expensive operations
to the full photo set.

- **Level 1 — Structured text matching**: Full-text search on `caption_long` +
  `tags` + `scene`. Target: millisecond latency.
- **Level 2 — CLIP vector semantic search**: Only triggered for complex/
  semantic queries. MUST only run on the candidate set from Level 1, not the
  full corpus.

**Rationale**: Text matching filters 90%+ of photos before any vector
computation. This keeps search fast on consumer hardware (no GPU needed for
most queries).

### IV. Agent 用于索引编排，而非实时搜索

The LLM Agent's role is strictly indexing orchestration, not search.

- **Indexing**: Agent orchestrates batch workflow — scan directories → EXIF
  extraction → multimodal model inference → structured data insertion
- **Search**: NO Agent. Pure local queries. 0 LLM cost.
- **LLM fallback in search**: ONLY when the user fails to get satisfactory
  results twice consecutively. This MUST be a deliberate, logged fallback.

**Rationale**: Running an agent loop on every search query destroys the
latency and cost model. The Agent is a build-time tool, not a runtime one.

### V. 隐私优先与功能聚焦

Privacy and scope discipline are non-negotiable design constraints.

**Privacy**:
- Core search pipeline MUST run fully offline: SQLite query + local CLIP model
- LLM annotation CAN use cloud APIs during prototyping but MUST have a local
  fallback path (e.g., Qwen-VL)
- No user data leaves the machine during search

**Scope**:
- Focus ONLY on the "describe → find" interaction
- NOT in scope: photo editing, sharing, cloud backup, auto-face-albums, video
  search
- The ONLY goal: verify whether natural language photo search is better than
  system albums

**Rationale**: Online-only photo search is a commodity. The differentiator is
offline-capable, privacy-preserving, cost-efficient search. Scope discipline
prevents the project from becoming an unfinishable photo management suite.

## 技术决策准则

All implementation decisions MUST follow these criteria, in priority order:

1. **Index time can be slow; search MUST be fast** — Optimize for the hot path
2. **Structured text matching first, vectors second** — Text search is
   sufficient for most queries
3. **Local over cloud wherever possible** — Offline-first architecture
4. **Run first, optimize quality later** — Get a working pipeline before
   polishing any single stage
5. **Simple over flexible** — YAGNI. Add abstraction when patterns repeat
   three times, not before.

## 开发路径

| Phase | Goal | Key Deliverables |
|-------|------|------------------|
| Phase 1: 标注管道 | Index pipeline running | scanner → EXIF → LLM annotation → SQLite |
| Phase 2: 搜索 CLI | Search algorithm validated | full-text search + CLIP vector search, terminal UX |
| Phase 3: Web 界面 | Usable interface | Next.js/Tailwind web UI, interview-ready demo |
| Phase 4: 移动端 (待定) | Mobile experience | If and only if Web UX validates the hypothesis |

**Platform strategy**: Web first. Mobile deferred. Rationale:
- Search algorithm is the core differentiator, not the UI
- Web iteration cycle: change search logic → refresh browser (5 min)
- Familiar tech stack (Next.js / Tailwind)
- Interview-friendly demo: open browser, show it working
- Core search logic is platform-agnostic (Python API → shared by Web and
  future mobile)

## Governance

- **This constitution supersedes all informal development practices**. Any
  practice not documented here is advisory, not mandatory.
- **Amendments**: MUST include documented rationale, version bump (see below),
  and a Sync Impact Report updating dependent templates.
- **Compliance check**: All specs, plans, and task lists MUST reference the
  relevant constitution principle(s) they implement. Any deviation MUST be
  justified in a Complexity Tracking section.
- **Complexity MUST be justified**: Every non-trivial architectural choice
  must document why a simpler alternative was rejected.
- **Runtime guidance**: Use the project-root `CONSTITUTION.md` for day-to-day
  development decisions. This file is the authoritative governance document
  for the spec-kit workflow.

**Version**: 1.0.0 | **Ratified**: 2026-06-05 | **Last Amended**: 2026-06-05
