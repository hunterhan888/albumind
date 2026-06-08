# Research: 语义搜索增强

## Technical Decisions

### CLIP Installation & CPU Performance

**Decision**: Install open-clip-torch with CPU-only torch.

**Rationale**:
- User has Intel Core Ultra 7 255H (16 cores) with 15GB RAM, no GPU
- CLIP ViT-B-32 on CPU: ~0.3-0.5s per image embedding, ~0.05s per text query
- For 45 photos: vector search completes in <1s
- For 1000 photos: ~3-5s (acceptable for the <15% of searches needing it)
- torch can be installed CPU-only: `pip install torch --index-url https://download.pytorch.org/whl/cpu`

**CPU benchmark estimates** (ViT-B-32, float32):
- Model load: ~5s (first run)
- Image embedding: 300-500ms per image
- Text embedding: 50-100ms per query
- Cosine similarity (1000 photos): ~1ms

### Embedding Backfill Strategy

**Decision**: Add CLI command `albumind embed` to backfill CLIP embeddings.

**Rationale**:
- Existing 45 photos were indexed without CLIP (unavailable at time)
- A new command processes all photos without embedding, generates them, and updates the DB
- Non-destructive: only updates the `embedding` column, leaves annotations intact
- Supports resume if interrupted

### Gallery Pagination API

**Decision**: Offset-based pagination (`page` + `page_size`).

**Rationale**:
- Simple, stateless, easy to implement
- SQLite supports `LIMIT ? OFFSET ?` efficiently
- Keyset pagination (cursor-based) is overkill for <10,000 photos
- Default page_size: 20

### Semantic Search Enhancement

**Decision**: Improve the existing `SearchEngine.search()` to propagate match_type information.

**Current behavior**: Vector search works but doesn't label results as "text" vs "vector".

**Improvement**: Each SearchResult now includes `matched_fields` with values like `["text:花", "vector:0.85"]` so the frontend can display explanations.

## Alternatives Considered

| Alternative | Rejected Because |
|-------------|-----------------|
| GPU acceleration | No NVIDIA GPU available |
| faiss vector index | Overkill for 45-1000 photos |
| Cloud CLIP API | Violates Principle V (offline-first) |
| Cursor-based pagination | Overkill for current scale |
