# Feature Specification: DeepSeek LLM Search & Enhanced Annotation

**Feature Branch**: `005-deepseek-llm-search`

**Created**: 2026-06-08

**Status**: Draft

**Input**: User description: 搜索结果准确度不高，1.改进标注系统提示词使结果更全面自然；2.引入DeepSeek V4 Flash在搜索时进行语义比对（页面可开关）

## User Scenarios & Testing *(mandatory)*

### User Story 1 — Improved Indexing Annotations (Priority: P1)

As a user, when all my photos are indexed, I want the AI-generated captions, scene descriptions, and tags to be more natural and comprehensive, so that text search can find relevant photos more accurately.

**Why this priority**: Better indexing data improves ALL searches (text and LLM-assisted) without any runtime cost. This is a one-time investment that benefits every subsequent search. Aligns with Constitution I (索引时烧钱，搜索时省钱).

**Independent Test**: Re-index existing 45 test photos with improved prompt → compare against old annotations → verify new annotations are more detailed and naturally describe subjects (e.g., photos of people have more specific descriptions).

**Acceptance Scenarios**:

1. **Given** a photo of a man, **When** indexed with the improved prompt, **Then** the caption and tags include human-centric descriptions (appearance, activity, expression) rather than just objects and scenery.
2. **Given** a photo that previously had generic tags like "户外" or "人物", **When** re-indexed, **Then** the new tags are more specific (e.g., "晨跑的中年男子", "公园长椅上的老人").
3. **Given** the full test photo set, **When** comparing old vs new annotations, **Then** at least 80% of photos show measurable improvement in caption detail (word count + specificity).

---

### User Story 2 — DeepSeek Semantic Search Toggle (Priority: P2)

As a user searching for photos, when text search fails to find what I want (e.g., searching "帅哥" returns no results), I want to toggle on "DeepSeek AI search" and re-run the query, so that the system uses AI to semantically match my query against all photo metadata and returns the best matches.

**Why this priority**: This directly solves the accuracy problem for complex/semantic queries that text matching cannot handle. The toggle design ensures Constitution I compliance (LLM only used when explicitly requested).

**Independent Test**: Search "帅哥" with toggle OFF → 0 results. Toggle ON → re-search → returns photos of people/men. Verify results include relevant photos even when text doesn't contain exact keywords.

**Acceptance Scenarios**:

1. **Given** the web UI with search toggle OFF (default), **When** user searches "帅哥", **Then** text search results are shown (possibly empty).
2. **Given** the web UI with search toggle ON, **When** user searches "帅哥", **Then** the system sends all photo metadata to DeepSeek V4 Flash for semantic matching and returns ranked results within 10 seconds.
3. **Given** the DeepSeek search is active, **When** the API call fails or times out, **Then** the UI gracefully falls back to text search results with an error notice.
4. **Given** the toggle is ON, **When** the user clears the search, **Then** the gallery view returns normally.

---

### User Story 3 — Search Result Explanation (Priority: P3)

As a user, I want to understand WHY a photo matched my semantic search query, so that I can trust and refine my searches.

**Why this priority**: Explanation builds user trust in AI-assisted search. Lower priority because the core value is in the search itself.

**Independent Test**: Toggle ON, search "帅哥" → each result shows a brief reason (e.g., "照片中有1位中年男性，符合'帅哥'的描述").

**Acceptance Scenarios**:

1. **Given** DeepSeek search results are displayed, **When** viewing a result, **Then** a short explanation is shown (e.g., "包含人物: 中年男性").
2. **Given** a search result, **When** the explanation references specific metadata, **Then** the cited metadata is actually present in that photo's structured data.

---

### Edge Cases

- **No API key configured**: When DeepSeek API key is missing, the toggle should be disabled/ hidden with a tooltip explaining the requirement.
- **Empty database**: When no photos are indexed, both text and LLM search return empty.
- **Network failure**: DeepSeek API timeout or error → fall back to text results + show error banner.
- **Rate limiting**: If DeepSeek API returns 429, show a "search too frequent" message and retry after cooldown.
- **Toggle state persistence**: Toggle state resets on page reload (default OFF).

## Functional Requirements *(mandatory)*

### FR-001: Enhanced Annotation Prompt

The indexing pipeline SHOULD use an improved system prompt that generates more natural, human-centric photo descriptions. The prompt MUST instruct the model to:

- Describe subjects in human terms (e.g., "中年男子跑步" not just "人")
- Include appearance, expression, activity, and context
- Use natural language that matches how humans search
- Generate 8-15 specific tags covering subjects, actions, objects, scene, style

The prompt SHOULD be configurable in `albumind.toml` under `[indexing]`.

### FR-002: DeepSeek Search API Endpoint

A new `/api/search/llm` endpoint SHALL be added to the FastAPI server. It accepts:

- `q`: search query string
- `limit`: max results (default 20)

The endpoint SHALL:

1. Load all photos' structured metadata (caption_short, caption_long, tags, scene, main_subjects, activities, people_count) from the database
2. Send a prompt to DeepSeek V4 Flash requesting it to rank the photos by relevance to the query
3. Parse the response and return a ranked list of photo IDs with relevance scores and explanations

The endpoint SHALL return 501 if the DeepSeek API key is not configured.

### FR-003: Web UI Search Toggle

The search interface SHALL add a toggle switch labeled "DeepSeek AI搜索" below the search box.

- Default: OFF
- When ON: search button triggers `/api/search/llm` instead of `/api/search`
- When ON: a subtle badge or color change indicates AI mode is active
- State: resets to OFF on page reload

### FR-004: Result Display for LLM Search

Search results from DeepSeek SHALL be displayed:

- Same card layout as regular search results
- Each result card SHALL display an explanation snippet (e.g., "匹配理由: 中年男性，户外跑步")
- Results SHALL show "DeepSeek AI" badge instead of score percentage

### FR-005: API Key Configuration

The DeepSeek API key SHALL be configured in `albumind.toml`:

```toml
[search]
deepseek_api_key = "sk-..."
deepseek_model = "deepseek/deepseek-v4-flash"
deepseek_base_url = "https://api.deepseek.com"
```

The config model (`config.py`) SHALL add a `SearchConfig` class with `deepseek_api_key`, `deepseek_model`, and `deepseek_base_url` fields.

## Success Criteria *(mandatory)*

1. **Annotation quality improvement**: At least 80% of re-indexed photos show measurable improvement in caption detail and tag specificity compared to previous annotations.
2. **Search quality improvement for semantic queries**: Queries like "帅哥", "看起来开心的人", "胖的照片" that previously returned 0 results MUST return relevant photos when DeepSeek search is toggled ON.
3. **Search speed**: DeepSeek-assisted search for up to 200 photos MUST complete within 10 seconds (API response time).
4. **Toggle discoverability**: The toggle switch MUST be visible and understandable without reading documentation (tooltip text is sufficient).
5. **Graceful degradation**: When DeepSeek API is unavailable, the toggle MUST be disabled with a clear explanation. When API fails mid-search, text results MUST be shown as fallback.
6. **Zero regression**: All existing 20 unit tests MUST continue to pass. Text search behavior with toggle OFF MUST be identical to current behavior.

## Key Entities *(mandatory)*

### SearchConfig (new, in config.py)

| Field | Type | Description |
|-------|------|-------------|
| `deepseek_api_key` | string | API key for DeepSeek |
| `deepseek_model` | string | Model name (default: deepseek/deepseek-v4-flash) |
| `enable_llm_expansion` | bool | (removed from earlier attempt, not part of this spec) |

### DeepSeek Search Response

| Field | Type | Description |
|-------|------|-------------|
| `photo_id` | int | Matched photo ID |
| `relevance_score` | float | 0-1 relevance score |
| `explanation` | string | Why this photo matches the query |
| `metadata_snapshot` | dict | Matching fields from structured data |

## Constraints *(mandatory)*

1. **Constitution I (搜索时省钱)**: DeepSeek search must be opt-in via toggle. Default text search must remain LLM-free. The toggle state resets on page reload.
2. **Constitution IV (Agent not for search)**: DeepSeek search is a direct LLM API call, not an agent loop. One query → one API call → parse results → display.
3. **Constitution V (隐私优先)**: Photo metadata (captions, tags, scenes) is sent to DeepSeek API, NOT the actual images. Users should be informed via tooltip on the toggle.
4. **Cost consciousness**: DeepSeek V4 Flash is priced at ~$0.02/M tokens. For 200 photos with ~200 tokens each of metadata, a search costs ~$0.0008. This MUST be documented on the toggle tooltip.

## Assumptions *(mandatory)*

1. DeepSeek V4 Flash API is available and accessible via OpenRouter (same as Qwen).
2. The user has a DeepSeek API key or OpenRouter key that supports DeepSeek models.
3. The existing database already has structured metadata for all indexed photos.
4. DeepSeek V4 Flash can reliably rank 200 photos by relevance in a single API call (the prompt fits within context window).
5. Annotation prompt improvements will be iterated manually based on result quality — no automated prompt tuning.
6. DeepSeek API is called directly via `https://api.deepseek.com/chat/completions` with OpenAI-compatible format (not via OpenRouter).

## Out of Scope *(mandatory)*

1. **CLIP vector search**: Not revived. DeepSeek search replaces the need for CLIP.
2. **Batch re-indexing UI**: Re-indexing is done via CLI (`albumind index --force`), not via web UI.
3. **Multi-modal search**: Only text metadata is sent to DeepSeek, not images.
4. **Search history or caching**: Each DeepSeek search is independent.
5. **Mobile support**: Toggle only on web UI for now.
