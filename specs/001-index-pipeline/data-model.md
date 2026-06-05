# Data Model: 标注管道 (Index Pipeline)

## Entities

### Photo

The source image file to be indexed.

| Field | Type | Description | Source |
|-------|------|-------------|--------|
| `id` | INTEGER PRIMARY KEY | Auto-increment ID | Database |
| `file_path` | TEXT NOT NULL | Absolute path to the photo file | Scanner |
| `file_hash` | TEXT NOT NULL | SHA-256 hash of file contents | Scanner |
| `file_size` | INTEGER | File size in bytes | Scanner |
| `file_format` | TEXT | Detected format (JPEG, PNG, WebP, HEIC) | Scanner |
| `taken_at` | TEXT | EXIF capture datetime (ISO 8601) | EXIF or LLM fallback |
| `gps_lat` | REAL | EXIF GPS latitude | EXIF or NULL |
| `gps_lng` | REAL | EXIF GPS longitude | EXIF or NULL |
| `camera_model` | TEXT | EXIF camera model | EXIF or NULL |
| `processing_state` | TEXT NOT NULL DEFAULT 'pending' | One of: pending, processing, done, failed, stale | Session |

**Identity rule**: `file_hash` is the unique identifier. A photo is considered
"the same" if its hash matches. `file_path` is tracked but not unique — a
photo moved to a new path produces the same hash and is detected as "already
indexed" (path is updated, not re-annotated).

**State transitions**:
```
pending → processing → done
pending → processing → failed (retryable)
failed → processing (via re-run)
done → stale (file missing on re-scan)
done → pending (hash changed on re-scan)
```

### Annotation

The structured LLM-generated metadata for a single photo. Stored as columns in
the `photos` table (not a separate table), since there is a 1:1 relationship.

| Field | Type | Description |
|-------|------|-------------|
| `caption_short` | TEXT | One-line summary (≤15 words) |
| `caption_long` | TEXT | Detailed description (2-4 sentences) |
| `scene` | TEXT | Scene classification |
| `tags` | TEXT | JSON array of semantic tags (6-18 items) |
| `main_subjects` | TEXT | JSON array of main subjects |
| `activities` | TEXT | JSON array of activities |
| `style_labels` | TEXT | JSON array of style labels |
| `quality_flags` | TEXT | JSON array of quality flags |
| `people_count` | INTEGER | Number of people detected (0 if none) |
| `embedding` | BLOB | CLIP embedding (512 float32 values, raw bytes) |
| `llm_provider` | TEXT | Which provider generated this annotation |
| `annotation_version` | INTEGER | Schema version for future migrations |
| `annotated_at` | TEXT | ISO 8601 timestamp of annotation |

**Validation rules**:
- `caption_short` MUST be non-empty and ≤15 words
- `tags` MUST have 6-18 items (JSON array)
- `people_count` MUST be ≥ 0
- `embedding` MUST be exactly 2048 bytes (512 × float32)
- `annotation_version` MUST be 1 for this schema

### IndexingSession

Tracks configuration and lifecycle of a single indexing run.

| Field | Type | Description |
|-------|------|-------------|
| `id` | INTEGER PRIMARY KEY | Auto-increment ID |
| `source_dir` | TEXT NOT NULL | Root directory being indexed |
| `db_path` | TEXT NOT NULL | Output database path |
| `llm_provider` | TEXT | Active LLM provider name |
| `llm_model` | TEXT | Active model name |
| `batch_size` | INTEGER DEFAULT 1 | Photos processed concurrently |
| `started_at` | TEXT | ISO 8601 start timestamp |
| `completed_at` | TEXT | ISO 8601 end timestamp (NULL if interrupted) |
| `total_photos` | INTEGER | Total photos discovered |
| `processed` | INTEGER | Successfully annotated count |
| `failed` | INTEGER | Failed annotation count |
| `skipped` | INTEGER | Skipped (already indexed) count |

### ProcessingResult

Returned at the end of each indexing run, summarizing outcomes.

| Field | Type | Description |
|-------|------|-------------|
| `total` | INTEGER | Total photos in this run |
| `new` | INTEGER | Newly indexed |
| `updated` | INTEGER | Re-indexed due to change |
| `skipped` | INTEGER | Skipped (unchanged) |
| `failed` | INTEGER | Failed annotations |
| `duration_seconds` | REAL | Wall-clock time |

## SQLite DDL

```sql
CREATE TABLE IF NOT EXISTS photos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    file_path TEXT NOT NULL,
    file_hash TEXT NOT NULL,
    file_size INTEGER,
    file_format TEXT,
    taken_at TEXT,
    gps_lat REAL,
    gps_lng REAL,
    camera_model TEXT,
    processing_state TEXT NOT NULL DEFAULT 'pending',
    caption_short TEXT,
    caption_long TEXT,
    scene TEXT,
    tags TEXT,              -- JSON array
    main_subjects TEXT,     -- JSON array
    activities TEXT,        -- JSON array
    style_labels TEXT,      -- JSON array
    quality_flags TEXT,     -- JSON array
    people_count INTEGER,
    embedding BLOB,         -- 512 × float32 raw bytes
    llm_provider TEXT,
    annotation_version INTEGER DEFAULT 1,
    annotated_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE UNIQUE INDEX idx_photos_hash ON photos(file_hash);
CREATE INDEX idx_photos_state ON photos(processing_state);
CREATE INDEX idx_photos_path ON photos(file_path);

-- Full-text search virtual table for Phase 2
-- (Created in Phase 2, schema reserved here for reference)
-- CREATE VIRTUAL TABLE photos_fts USING fts5(
--     caption_short, caption_long, tags, scene, main_subjects, activities,
--     content='photos', content_rowid='id'
-- );

CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_dir TEXT NOT NULL,
    db_path TEXT NOT NULL,
    llm_provider TEXT,
    llm_model TEXT,
    batch_size INTEGER DEFAULT 1,
    started_at TEXT,
    completed_at TEXT,
    total_photos INTEGER DEFAULT 0,
    processed INTEGER DEFAULT 0,
    failed INTEGER DEFAULT 0,
    skipped INTEGER DEFAULT 0
);
```

## Entity Relationships

```
Photo (1) ──── (0..1) Annotation  (embedded in same table, 1:1)
Session (1) ── (many) Photos       (one session processes many photos)
```

No foreign key between session and photos — the photos table is persistent
across sessions. Each session discovers files and updates the photos table
independently.
