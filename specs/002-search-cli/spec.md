# Feature Specification: 搜索 CLI (Search CLI)

**Feature Branch**: `002-search-cli`

**Created**: 2026-06-06

**Status**: Draft

**Input**: User description: "搜索功能是基于第一步生成的结构化数据的，当用户使用自然语言形容想找某张照片或者某类照片的时候，对已经生成的结构化数据进行搜索，这一步要尽可能的快，然后根据搜索的结果展示对应的照片，这里照片可能是一张或者多张，也可能找不到，所有情况都需要处理。"

## Clarifications

### Session 2026-06-06

No clarifications needed — the constitution already defines the search architecture (Principle III: two-stage filter) and cost model (Principle I: 80% text, 15% vector, <5% LLM). Scope and constraints are inherited from Phase 1 data model.

**Constitution Alignment**:
- **Principle I** (索引时烧钱，搜索时省钱): Search phase IS where savings happen. Target: 80%+ of searches cost zero LLM calls.
- **Principle III** (两级过滤设计): Two-stage filter (text → vector) is the core search architecture.
- **Principle IV** (Agent 用于索引编排): NO Agent in search. Pure local queries.
- **Principle V** (隐私优先): Search runs fully offline. No data leaves the machine.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Natural Language Text Search (Priority: P1)

As a user, I want to type a natural language description of a photo and get matching results from my indexed photo library, so I can find photos without manually browsing folders.

**Why this priority**: This is the core value proposition of the entire project. Text search on structured metadata (caption, tags, scene) covers 80%+ of searches and requires zero LLM cost.

**Independent Test**: Can be fully tested by running `albumind search "beach sunset"` against a database with known annotations and verifying the correct photos are returned.

**Acceptance Scenarios**:

1. **Given** a database with indexed photos containing the tag "beach", **When** the user searches for "beach", **Then** all photos tagged with "beach" are returned, ordered by relevance
2. **Given** a database with photos, **When** the user searches for a photo using words from its `caption_long`, **Then** the photo is returned in the results
3. **Given** a search query, **When** no photos match the query, **Then** the system displays "No photos found" with a suggestion to try different keywords
4. **Given** a database with photos across multiple scenes (indoor, outdoor, street), **When** the user searches for "outdoor", **Then** only photos classified as "outdoor" are returned

---

### User Story 2 - Semantic/Vector Search for Vague Queries (Priority: P1)

As a user, I want to search using vague or emotional descriptions (e.g., "看起来累", "光线好看", "很热闹") and get relevant results, so I can find photos even when I can't describe them with exact keywords.

**Why this priority**: Vector search handles the 15% of searches that text matching can't satisfy. Together with text search (US1), this covers 95% of real-world search needs.

**Independent Test**: Can be tested by indexing photos with known visual characteristics and verifying that vague queries return the expected photos as top results.

**Acceptance Scenarios**:

1. **Given** a database with indexed photos containing CLIP embeddings, **When** the user searches for "看起来很累", **Then** the system first runs text search, then runs vector search on the filtered candidate set, returning combined results
2. **Given** a search query that has good text matches, **When** searching, **Then** vector search is NOT triggered (text matching is sufficient per Principle III)
3. **Given** a search query with no text matches, **When** searching, **Then** vector search is automatically triggered against the full corpus

---

### User Story 3 - View Search Results in Terminal (Priority: P1)

As a user, I want to see search results displayed in my terminal with photo filename, thumbnail preview (ASCII or metadata summary), and relevance score, so I can quickly identify the photos I'm looking for.

**Why this priority**: Without visible results, the search is useless. Terminal UX is the Phase 2 delivery target per the development path.

**Independent Test**: Run a search and verify the terminal output shows correctly formatted results with all required fields.

**Acceptance Scenarios**:

1. **Given** a search that returns multiple photos, **When** results are displayed, **Then** each result shows: file name, caption_short, scene, matched tags, and relevance score
2. **Given** a search that returns exactly one photo, **When** the result is displayed, **Then** the single photo details are shown prominently
3. **Given** a search result, **When** displayed, **Then** the user can press a number key to open the photo with the system image viewer
4. **Given** a database with no photos indexed, **When** the user searches, **Then** the system displays "No photos indexed yet. Run `albumind index` first."

---

### User Story 4 - LLM-Assisted Search for Complex Queries (Priority: P3)

As a user, I want the system to use an LLM to interpret complex queries that fail both text and vector search, so I can find photos that require deeper understanding.

**Why this priority**: Per constitution, only <5% of searches should fall back to LLM. This is nice-to-have and must be a deliberate, logged fallback.

**Independent Test**: Run a deliberately vague query and verify the LLM fallback is triggered with appropriate logging.

**Acceptance Scenarios**:

1. **Given** a search query that returns unsatisfactory results, **When** the user retries the same query, **Then** the system logs a deliberate LLM fallback and uses it to reinterpret the search (per Principle IV)
2. **Given** an LLM-assisted search, **When** completed, **Then** the system logs that an LLM was used, so the user is aware of the cost

### Edge Cases

- What happens when the search query is empty? (Show help text with usage examples)
- What happens when the database file doesn't exist? (Show error with instructions to run `albumind index` first)
- How does the system handle special characters in queries? (Strip/escape non-alphanumeric characters)
- What if text search returns too many results? (Limit to top 50, show "and N more" message)
- What if CLIP model is not installed (no torch/open_clip)? (Fall back to text-only search with a warning)
- How does the system handle extremely long queries? (Truncate to 200 characters with a warning)

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST perform full-text search on `caption_short`, `caption_long`, `tags`, `scene`, and `main_subjects` fields from the Phase 1 database
- **FR-002**: System MUST return results sorted by relevance score (text match weight)
- **FR-003**: System MUST support searching by multiple space-separated keywords (AND logic by default)
- **FR-004**: System MUST limit search results to a configurable maximum (default: 50)
- **FR-005**: System MUST support CLIP vector semantic search as a second-stage filter, triggered only when text search yields fewer than N results (configurable threshold, default: 3)
- **FR-006**: Vector search MUST run on the candidate set from text search, not the full corpus (per Principle III)
- **FR-007**: System MUST display search results in the terminal showing: file name, caption_short, scene, matched keywords/tags, and similarity score (0-100%)
- **FR-008**: System MUST allow the user to open a photo with the system image viewer by selecting a result number
- **FR-009**: System MUST handle zero results gracefully: display "No photos found" with suggestions
- **FR-010**: LLM-assisted search fallback MUST be a deliberate, logged opt-in after two consecutive unsatisfactory searches (per Principle IV)
- **FR-011**: All search operations MUST run locally with zero data leaving the machine (per Principle V)
- **FR-012**: System MUST work without CLIP/torch installed, falling back to text-only search with a warning message

### Key Entities

- **SearchQuery**: User's natural language input string, parsed into keywords and optionally a vector embedding
- **SearchResult**: A single matching photo with relevance score, matched fields, and file path
- **SearchSession**: The full search lifecycle including: query → text search → optional vector search → optional LLM fallback → results display

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Text search returns results in under 500ms for a library of 1,000 indexed photos
- **SC-002**: Combined text + vector search completes in under 3 seconds for a library of 1,000 photos
- **SC-003**: 80%+ of realistic user queries are satisfied by text-only search (no vector or LLM needed)
- **SC-004**: User can find a specific photo by describing it in natural language within 3 attempts
- **SC-005**: Zero user data is transmitted during search (verified by network monitoring)

## Assumptions

- Phase 1 database schema is finalized and stable
- Phase 1 CLIP embeddings (512-dim float32) exist in the `photos` table
- The SQLite database is local and accessible via the same path conventions as Phase 1
- The user has Python 3.10+ and the CLI tool installed from Phase 1
- CLIP vector search is optional; the system works without torch/open_clip
- Terminal cannot display actual images; photos are opened via system viewer (`xdg-open`, `open`, `start`)
- FTS5 (SQLite full-text search) is available in the standard Python SQLite build
- LLM fallback uses the same provider abstraction from Phase 1 (default: Qwen)
