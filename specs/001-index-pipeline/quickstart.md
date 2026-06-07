# Quickstart: 标注管道 (Index Pipeline)

Validate the indexing feature end-to-end.

## Prerequisites

- Python 3.11+
- A set of test photos in `test_photos/` (supplied with the project)
- API key for at least one LLM provider (Qwen/DashScope, Kimi, or MiniMax)

## Setup

```bash
# Create and activate virtual environment
uv venv
source .venv/bin/activate

# Install dependencies
uv pip install -e ".[dev]"

# Export API key for default provider (Qwen/OpenRouter)
export OPENROUTER_API_KEY="sk-..."

# Or use alternatives:
# export MOONSHOT_API_KEY="sk-..."
# export MINIMAX_API_KEY="sk-..."
```

## Validation Scenarios

### Scenario 1: Dry-run scan (no API calls, no database writes)

```bash
albumind index --dry-run test_photos/
```

**Expected output**: Lists all discovered photos with file path, format, size,
and EXIF preview (taken_at, GPS if available). No database created.

**Pass condition**: Correct count of photos displayed. No API calls made.

---

### Scenario 2: Full index of test photos

```bash
albumind index --db test_index.db test_photos/
```

**Expected output**: Real-time progress ("12/20 processed, estimated 5m
remaining"). Final summary ("20 succeeded, 0 failed, 0 skipped").

**Pass conditions**:
- Exit code 0
- `test_index.db` created and contains 20 rows in `photos` table
- All 20 rows have `processing_state = 'done'`
- At least 95% of annotation fields are non-null
- Each row has valid `embedding` BLOB (2048 bytes)

```bash
# Verify
sqlite3 test_index.db "SELECT COUNT(*) FROM photos;"
# → 20
sqlite3 test_index.db "SELECT COUNT(*) FROM photos WHERE processing_state = 'done';"
# → 20
sqlite3 test_index.db "SELECT file_path, caption_short FROM photos LIMIT 5;"
# → Shows path and caption for each
```

---

### Scenario 3: Resume after interruption

```bash
# Start indexing, interrupt with Ctrl+C after a few seconds
albumind index --db test_index.db test_photos/

# Re-run
albumind index --db test_index.db test_photos/
```

**Expected output**: Second run detects "X already indexed, Y new" and only
processes incomplete photos.

**Pass condition**: No photos re-annotated. Only previously `pending` or
`failed` photos are processed.

---

### Scenario 4: Incremental index (new photos added)

```bash
# After initial index, add a few new photos to test_photos/
cp more_photos/*.jpg test_photos/

# Re-run
albumind index --db test_index.db test_photos/
```

**Expected output**: Detects "X already indexed, Y new" and indexes only
the new files.

**Pass condition**: Existing photos have unchanged `annotated_at` timestamp.
Only new photos are annotated.

---

### Scenario 5: Error handling (corrupted file)

```bash
# Create a corrupted JPEG
echo "not a real image" > test_photos/corrupt.jpg

albumind index --db test_index.db test_photos/
```

**Expected output**: Pipeline skips `corrupt.jpg` with a warning log line,
continues processing remaining photos.

**Pass condition**: Exit code 0 (or 1 if any real photos failed). All valid
photos annotated. Corrupted file marked `failed`.
