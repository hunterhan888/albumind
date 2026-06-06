# Data Model: 搜索 CLI (Search CLI)

## Overview

Search CLI reuses the Phase 1 `photos` table and `sessions` table.
No new persistent tables are needed. This document describes the
search-specific entities and the FTS5 virtual table.

## FTS5 Virtual Table

Created on top of the `photos` table for full-text search.
Reserved in Phase 1 DDL as a comment — now to be activated.

```sql
-- Create FTS5 virtual table (content-sync with photos table)
CREATE VIRTUAL TABLE IF NOT EXISTS photos_fts USING fts5(
    caption_short,
    caption_long,
    tags,
    scene,
    main_subjects,
    content='photos',
    content_rowid='id',
    tokenize='unicode61'
);

-- Triggers to keep FTS5 in sync with photos table
CREATE TRIGGER IF NOT EXISTS photos_ai AFTER INSERT ON photos BEGIN
    INSERT INTO photos_fts(rowid, caption_short, caption_long, tags, scene, main_subjects)
    VALUES (new.id, new.caption_short, new.caption_long, new.tags, new.scene, new.main_subjects);
END;

CREATE TRIGGER IF NOT EXISTS photos_ad AFTER DELETE ON photos BEGIN
    INSERT INTO photos_fts(photos_fts, rowid, caption_short, caption_long, tags, scene, main_subjects)
    VALUES ('delete', old.id, old.caption_short, old.caption_long, old.tags, old.scene, old.main_subjects);
END;

CREATE TRIGGER IF NOT EXISTS photos_au AFTER UPDATE ON photos BEGIN
    INSERT INTO photos_fts(photos_fts, rowid, caption_short, caption_long, tags, scene, main_subjects)
    VALUES ('delete', old.id, old.caption_short, old.caption_long, old.tags, old.scene, old.main_subjects);
    INSERT INTO photos_fts(rowid, caption_short, caption_long, tags, scene, main_subjects)
    VALUES (new.id, new.caption_short, new.caption_long, new.tags, new.scene, new.main_subjects);
END;
```

**Note**: The `tags` and `main_subjects` fields are stored as JSON TEXT
in the `photos` table. FTS5 indexes them as plain text, which allows
searching for individual tag values (e.g., `MATCH 'beach'` will match
a photo whose tags JSON contains "beach").

## Search Entities

### SearchQuery

The user's natural language input, transformed for search.

| Field | Type | Description |
|-------|------|-------------|
| `raw` | str | Original user input |
| `sanitized` | str | Cleaned input (stripped, truncated to 200 chars) |
| `tokens` | list[str] | Space-separated keywords / FTS5 terms |
| `embedding` | bytes (optional) | CLIP text encoder embedding (512 × float32) |

### SearchResult

A single matching photo with relevance information.

| Field | Type | Description |
|-------|------|-------------|
| `rank` | int | Position in results (1-indexed) |
| `photo` | Photo | The matched photo (from `photos` table) |
| `score` | float | Normalized relevance score (0.0-1.0) |
| `matched_fields` | list[str] | Which fields matched (caption, tags, scene, ...) |
| `search_type` | str | How it was found: "text", "vector", "hybrid" |

### SearchResults

Collection returned to the CLI for display.

| Field | Type | Description |
|-------|------|-------------|
| `query` | str | The original search query |
| `results` | list[SearchResult] | Matching photos (max 50) |
| `total_count` | int | Total matches found |
| `search_type` | str | Which search level was used: "text", "vector", "combined" |
| `duration_ms` | float | Search execution time |
| `llm_fallback_used` | bool | Whether LLM was triggered (P3 only) |

## Relationships

```
SearchQuery (1) ── produces ──► SearchResults (1)
                                     │
                                     ├── SearchResult (0..N) ──► Photo (via photos table)
                                     │
                                     └── search_type: "text" | "vector" | "combined"
```
