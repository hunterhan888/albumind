# Research: 标注管道 (Index Pipeline)

## Technical Decisions

### LLM Provider Abstraction

**Decision**: Define a common `Annotator` interface with provider-specific
implementations for OpenAI-compatible APIs (Kimi/Moonshot, MiniMax).

**Rationale**: Both Kimi and MiniMax expose OpenAI-compatible API endpoints,
so a single HTTP client abstraction handles both. The interface returns a
Pydantic `Annotation` object, decoupling the pipeline from provider-specific
response parsing.

**Provider details**:
- **Kimi (Moonshot)**: API base `https://api.moonshot.cn/v1`, supports
  `kimi-vl-*` multimodal models. OpenAI-compatible chat completions format.
- **MiniMax**: API base `https://api.minimax.chat/v1`, supports
  `MiniMax-VL-*` multimodal models. Also OpenAI-compatible.
- **Future local**: Qwen-VL via Ollama or HuggingFace transformers, wrapped
  in the same `Annotator` interface.

**Alternatives considered**:
- Single hardcoded provider (rejected: violates FR-006 flexibility requirement)
- LangChain-style abstraction (rejected: too heavy for a CLI tool;
  a thin interface is sufficient)

### CLIP Embedding Model

**Decision**: Use `open_clip` with `ViT-B-32` model. Embedding dimension: 512.

**Rationale**: ViT-B-32 offers the best quality-to-speed ratio for a prototype.
It's well-supported, lightweight enough to run on CPU for 100 photos, and its
512-dim vectors are compatible with SQLite vector extensions.

**Storage strategy**: Store embeddings as JSON-serialized float arrays in
SQLite (prototype). Migrate to `sqlite-vec` or `faiss` for Phase 2 when
vector search performance matters.

**Alternatives considered**:
- `sentence-transformers/clip-ViT-B-32` — same model, different package.
  Chose `open_clip` for broader model zoo and better ONNX export support.
- OpenAI CLIP API (rejected: violates offline-first principle V)

### EXIF Extraction

**Decision**: Use `Pillow`'s built-in `_getexif()` for basic EXIF (taken_at,
camera model, orientation) and `piexif` for GPS coordinates.

**Rationale**: Pillow is already required for image loading. GPS extraction
requires piexif's more robust EXIF parsing. Keeping it to two well-maintained
libraries avoids unnecessary dependencies.

**Alternatives considered**:
- `exifread` (rejected: no Pillow integration)
- `pyexiv2` (rejected: C++ binding complexity, Windows build issues)

### SQLite Schema Design

**Decision**: Single `photos` table with all annotation fields as columns
plus a `processing_state` column for checkpoint/resume support.

**Rationale**:
- Single table = simple queries, no joins for search.
- `processing_state` (pending/processing/done/failed) enables resume and
  incremental indexing without a separate session table.
- Vector embeddings stored as BLOB (prototype) → Phase 2 migration to
  sqlite-vec column.

### CLI Framework

**Decision**: Use `click` for the CLI framework.

**Rationale**: Battle-tested, minimal boilerplate, good argument parsing,
built-in help generation. `typer` (click with type hints) is a valid
alternative if type-safety is preferred.

### Indexing Resume Strategy

**Decision**: Track processing state in the SQLite `photos` table. On startup,
scan the filesystem and compare against the database:
- New files (not in DB) → add with state `pending`
- Changed files (hash mismatch) → update and re-mark `pending`
- Existing files (unchanged) → leave as `done`
- Missing files → mark as `stale` (not re-processed)

**Rationale**: No separate state file needed. The database IS the checkpoint.
Atomicity guaranteed by SQLite transactions.

### Annotation Prompt Design

**Decision**: Use a structured JSON output schema in the LLM prompt.

**Rationale**: Most multimodal LLMs support JSON mode or system-prompt
structured output. The prompt includes:
- System: "You are a photo annotation assistant. Output valid JSON only."
- User: The image + "Describe this photo and output JSON with fields:
  caption_short, caption_long, scene, tags[], main_subjects[], 
  activities[], style_labels[], quality_flags[], people_count"

**Fallback**: If JSON parsing fails, retry once with explicit instructions.
If still failing, mark the photo as `failed` with the raw LLM response stored
for debugging.

### Dependency Management

**Decision**: `pyproject.toml` with `pip`/`uv` as package manager.

**Dependencies**:
- `click` — CLI framework
- `pillow`, `piexif` — EXIF extraction
- `open-clip-torch`, `torch` — CLIP embeddings
- `httpx` — LLM API calls
- `pydantic` — data models, config validation
- `structlog` — structured logging
- `pytest` — testing

## Alternatives Considered (Summary)

| Alternative | Rejected Because |
|-------------|-----------------|
| LangChain for LLM abstraction | Overkill for a single-use-case pipeline |
| MongoDB/PostgreSQL for storage | SQLite is zero-dependency, file-based, and sufficient for single-user |
| AsyncIO for concurrent indexing | Adds complexity; threaded approach with ThreadPoolExecutor is simpler |
| Docker container for distribution | Premature for prototyping phase |
| Cloud storage integration | Out of scope per Principle V (privacy first) |
