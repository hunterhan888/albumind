# Feature Specification: 标注管道 (Index Pipeline)

**Feature Branch**: `001-index-pipeline`

**Created**: 2026-06-05

**Status**: Draft

## Clarifications

### Session 2026-06-05

- Q: Primary LLM provider for annotation? → A: API-agnostic abstraction; primary test providers are cost-effective multimodal models (Kimi / MiniMax).
- Q: Incremental indexing behavior on re-run? → A: Auto-detect new/changed photos via fast hash scan; index only what's new or modified.
- Q: Annotation cost budget tolerance? → A: Dev/test uses ~100 photos; prefer cheapest model possible, with local model as the long-term goal.

**Constitution Alignment**:
- **Principle I** (索引时烧钱，搜索时省钱): This pipeline is where the upfront LLM cost is spent. Search phase benefits.
- **Principle II** (结构化标注是第一优先级): The pipeline produces the structured annotation schema.
- **Principle IV** (Agent 用于索引编排): Agent orchestrates the batch indexing workflow.
- **Principle V** (隐私优先): Data stays local; cloud LLM acceptable for prototyping.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Initialize and Configure Indexing Session (Priority: P1)

As a user, I want to configure the indexing pipeline (input directory, LLM provider,
output database location) and start a new indexing session, so I can have my
photos annotated and stored for later search.

**Why this priority**: Without configuration and initialization, no pipeline can run.
This is the entry point.

**Independent Test**: Can be fully tested by running the pipeline with a known
test photo directory and verifying that an SQLite database is created at the
configured output path.

**Acceptance Scenarios**:

1. **Given** a directory containing 5 test photos, **When** the user runs the
   indexing command with that directory as input, **Then** an SQLite database is
   created at the specified output path
2. **Given** the pipeline starts, **When** it encounters an invalid photo file
   (corrupted JPEG), **Then** it skips the file, logs the error, and continues
   processing remaining photos without crashing

---

### User Story 2 - Batch Index Photos with Structured Metadata (Priority: P1)

As a user, I want the pipeline to scan all photos in my directory, extract EXIF
data, and generate structured metadata via multimodal LLM annotation, so that
each photo has searchable caption, tags, scene, subjects, and activities.

**Why this priority**: This is the core value proposition of the indexing phase.
Without it, search is impossible.

**Independent Test**: Can be tested by running the pipeline against a test set
of diverse photos (indoor, outdoor, people, objects) and verifying the output
database contains all required fields from the schema for each photo.

**Acceptance Scenarios**:

1. **Given** a pipeline configured with a test directory of 10 diverse photos,
   **When** the pipeline completes indexing, **Then** the SQLite database contains
   exactly 10 rows, each with non-null values for `caption_short`, `caption_long`,
   `scene`, `tags`, `main_subjects`, `activities`, `taken_at`, and `embedding`
2. **Given** a photo with valid EXIF data, **When** indexed, **Then** the `taken_at`
   and `gps_lat`/`gps_lng` fields are populated from EXIF, not from the LLM
3. **Given** a photo without EXIF (e.g., screenshot), **When** indexed, **Then**
   the pipeline gracefully sets `gps_lat`/`gps_lng` to NULL and marks `taken_at`
   as unknown, without crashing

---

### User Story 3 - Resume Interrupted Indexing Session (Priority: P2)

As a user, I want to interrupt and resume the indexing pipeline without
re-processing already-indexed photos, so that indexing large photo libraries
is practical even with intermittent availability.

**Why this priority**: Essential for real-world use but not required for initial
validation of the pipeline concept.

**Independent Test**: Start indexing on a directory of 100 photos, interrupt after
20, verify checkpoint file or database markers, then resume and confirm only 80
new photos are processed.

**Acceptance Scenarios**:

1. **Given** a running indexing session that processed 20 out of 100 photos,
   **When** the user cancels and restarts, **Then** only the 80 unprocessed photos
   are annotated (verified by timestamps in the database)
2. **Given** a resumed session, **When** one of the new photos fails annotation,
   **Then** the error is logged, the photo is skipped, and processing continues
   without re-processing previously completed photos

---

### User Story 4 - View Indexing Progress and Summary (Priority: P3)

As a user, I want to see real-time progress (photos processed / total, estimated
time remaining) and a final summary report (how many succeeded, failed, skipped),
so I understand the pipeline's status and results.

**Why this priority**: Nice-to-have for user experience but not required for
pipeline functionality.

**Independent Test**: Run pipeline on a test set and observe progress output;
verify final summary matches expected counts.

**Acceptance Scenarios**:

1. **Given** a running pipeline with 50 photos, **When** it processes photos,
   **Then** the user sees live progress updates (e.g., "12/50 processed,
   estimated 3m remaining")
2. **Given** 5 photos fail annotation, **When** the pipeline finishes, **Then**
   the summary shows "45 succeeded, 5 failed, 0 skipped"

### Edge Cases

- What happens when photos are added to the directory mid-indexing? (Not
  supported in v1 — must restart to detect new files)
- How does the system handle unsupported file formats? (Skip with warning log)
- How does the system handle network failures during LLM API calls? (Retry with
  exponential backoff up to 3 attempts, then fail that photo and continue)
- How does the system handle duplicate photos? (Check file hash; skip if already
  indexed)

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST scan a user-specified directory recursively and
  discover all supported image files (JPEG, PNG, WebP, HEIC)
- **FR-002**: System MUST extract EXIF metadata (capture time, GPS coordinates,
  camera model) from each supported photo
- **FR-003**: System MUST call a multimodal LLM via an API-agnostic
  abstraction layer to generate structured annotations: caption_short,
  caption_long, scene, tags (6-18), main_subjects, activities,
  style_labels, quality_flags
- **FR-004**: System MUST generate a CLIP embedding vector for each photo
- **FR-005**: System MUST store all metadata in an SQLite database according
  to the album-assetizer schema defined in the project constitution
- **FR-006**: System MUST support configurable LLM provider (cloud API or local
  model) via a configuration file or environment variables; default provider
  is Qwen (OpenRouter, model qwen/qwen3-vl-8b-instruct), with Kimi and
  MiniMax as alternative options
- **FR-007**: System MUST track which photos have been indexed (by file hash
  and path) to support resume after interruption AND auto-detect new/changed
  photos on subsequent runs
- **FR-008**: System MUST print real-time progress and a final summary upon
  completion (MVP includes basic progress output like "3/10 processed";
  full progress bar with ETA is deferred to User Story 4 at P3)
- **FR-009**: System MUST handle annotation failures gracefully (log error,
  skip failed photo, continue processing)
- **FR-010**: System MUST support batch processing with configurable
  concurrency (default: 1, to avoid overwhelming the LLM API)
- **FR-011**: System MUST verify file integrity before processing (skip
  corrupted files)

### Key Entities

- **Photo**: Source image file with file path, hash, format detected
- **Annotation**: Structured metadata for a single photo (all 12+ schema
  fields) generated by the LLM
- **IndexingSession**: Configuration + progress state tracking for one run
- **ProcessingResult**: Outcome summary (succeeded / failed / skipped counts)
  for a completed or interrupted session

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: User can start indexing on a directory of 100 test photos and the
  pipeline completes without manual intervention
- **SC-002**: 95%+ of annotation fields are non-null for non-edge-case photos
  (clear, well-lit, single-subject)
- **SC-003**: Indexing 100 test photos completes in under 30 minutes using a
  cost-effective cloud multimodal LLM API
- **SC-004**: After interruption and resume, exactly 0 previously-indexed
  photos are re-processed
- **SC-005**: The database schema supports all search queries planned for
  Phase 2 (full-text search + CLIP vector search) without schema migration

## Assumptions

- Dev/test uses a curated set of ~100 photos; scaling to larger libraries is
  deferred until Phase 2 validates the search hypothesis
- Phase 1 runs as a CLI tool (no GUI required)
- Phase 1 uses cloud LLM APIs during prototyping (Qwen / OpenRouter as the
  default provider, model qwen/qwen3-vl-8b-instruct, at ~$0.08/M input tokens);
  Kimi and MiniMax are available as alternatives
- HEIC/HEIF support may require additional dependencies; fallback formats are
  JPEG and PNG
- The user can configure API keys and model selection via environment
  variables or a config file
- Batch size of 1 (single photo at a time) is the safe default; parallelism
  is opt-in and subject to API rate limits
