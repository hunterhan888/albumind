# Research: 搜索 CLI (Search CLI)

## Technical Decisions

### Full-Text Search Engine

**Decision**: Use SQLite FTS5 via the `sqlite3` stdlib module.

**Rationale**:
- SQLite FTS5 is built into Python's stdlib (no extra dependency)
- Creates a virtual table over the `photos` table with full-text indexing on `caption_short`, `caption_long`, `tags`, `scene`, `main_subjects`
- Supports BM25 ranking with built-in `rank` function
- Millisecond latency for 1,000-10,000 rows
- Zero setup — no external service, no config files

**Implementation approach**:
- Create FTS5 virtual table: `CREATE VIRTUAL TABLE photos_fts USING fts5(caption_short, caption_long, tags, scene, main_subjects, content='photos', content_rowid='id')`
- This is already reserved in the Phase 1 DDL (as a comment)
- Keep FTS5 index in sync with the photos table via triggers or content-sync
- Query with: `SELECT * FROM photos_fts WHERE photos_fts MATCH ? ORDER BY rank`

**Alternatives considered**:
- Elasticsearch / Meilisearch (rejected: overkill for CLI tool, requires external service, violates offline-first)
- Whoosh (pure Python search library, rejected: slower than FTS5, extra dependency)
- Manual LIKE/INSTR queries (rejected: no ranking, slow on large datasets)

### Query Embedding for Vector Search

**Decision**: Use open_clip's text encoder to embed search queries into the same 512-dim space as photo embeddings.

**Rationale**:
- Phase 1 already uses open_clip ViT-B-32 for photo embeddings
- open_clip provides a text encoder that maps text → same embedding space
- Query embedding = `model.encode_text(tokenizer(text))` → 512-dim float32 vector
- No additional model download needed (same model as Phase 1)

**Implementation approach**:
- Reuse the same open_clip model loaded in `src/albumind/embedding.py`
- Add a `embed_query(query: str) -> bytes` function
- Compare query embedding against stored photo embeddings via cosine similarity

### Vector Similarity Computation

**Decision**: Use numpy for cosine similarity on CPU.

**Rationale**:
- numpy is already a dependency (installed with torch)
- Cosine similarity: `dot_product / (norm_a * norm_b)` — simple numpy ops
- For 1,000 photos × 512-dim: ~0.5ms on modern CPU
- No GPU needed (constitution: offline-first on consumer hardware)

**Alternatives considered**:
- faiss (rejected: heavy dependency, not needed for 1,000-10,000 scale)
- sqlite-vec extension (rejected: requires C extension build, too early for prototype)
- Pure Python loops (rejected: too slow, 100x slower than numpy)

### Two-Stage Search Flow

**Decision**: Always run text search first. Vector search only if text results < threshold.

**Algorithm**:
```
1. Parse query → sanitized keywords
2. FTS5 text search on photos_fts
3. If text results_count >= THRESHOLD (default: 3) → return text results
4. If text results_count < THRESHOLD:
   a. Embed query using CLIP text encoder
   b. If text results exist → compute vector similarity on text candidate set
   c. If text results = 0 → fall back to full corpus vector search
   d. Return combined/reranked results
5. Limit to MAX_RESULTS (default: 50)
```

### Query Parsing Strategy

**Decision**: Simple keyword extraction with AND logic.

**Rationale**:
- Split query on whitespace, strip punctuation
- Each word becomes an FTS5 term (AND by default)
- For Chinese queries: FTS5 supports CJK tokenization via `tokenize=unicode61` or custom tokenizers
- Since Chinese text doesn't use spaces, consider a simple character n-gram approach or rely on Phase 1 annotation fields already being in Chinese/English

**CJK consideration**: SQLite FTS5's default `unicode61` tokenizer handles CJK characters poorly (treats each character as a token). For Chinese search, two approaches:
- Option A: Use `tokenize=unicode61 "tokenchars=..."` to keep multi-char tokens
- Option B: Store tags/keywords as individual words and search those directly
- **Decision**: Option B — Since Phase 1 already generates structured tags, scene, and keywords, FTS5 on the English/Chinese description text combined with exact tag matching gives good results without CJK tokenizer complexity.

### Terminal Result Display

**Decision**: Tabular output with photo index, filename, caption, scene, tags, score.

**Format**:
```
搜索结果 "beach sunset":
───┬──────────────────────┬──────────────────────────┬──────────┬─────────┬──────
 # │ 文件名               │ 描述                     │ 场景     │ 标签    │ 匹配度
───┼──────────────────────┼──────────────────────────┼──────────┼─────────┼──────
 1 │ beach_sunset.jpg     │ Sunset at the beach...   │ outdoor  │ beach,  │ 95%
 2 │ family_beach.jpg     │ Family playing...        │ outdoor  │ beach,  │ 87%
───┴──────────────────────┴──────────────────────────┴──────────┴─────────┴──────
输入照片编号打开 (0 = 退出): 1
```

## Alternatives Considered (Summary)

| Alternative | Rejected Because |
|-------------|-----------------|
| Elasticsearch/Meilisearch | External service, violates offline-first |
| Whoosh (pure Python search) | Slower than SQLite FTS5, extra dependency |
| faiss vector search | Too heavy for 1K-10K scale |
| sqlite-vec extension | Requires C build, premature for prototype |
| LLM-on-every-query | Violates Principle I (cost model) |
| GUI/web for Phase 2 | Constitution says terminal UX first |
