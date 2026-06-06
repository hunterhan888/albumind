# Quickstart: 搜索 CLI (Search CLI)

Validate the search feature end-to-end using the Phase 1 indexed database.

## Prerequisites

- Phase 1 index pipeline installed and working
- A database with at least 10-20 indexed photos (from Phase 1 `albumind index`)
- Python 3.10+

## Setup

No additional setup needed — search uses the same codebase as Phase 1.

```bash
# Activate virtual environment (from Phase 1)
source .venv/bin/activate

# If torch/open_clip not installed, text-only search still works
# For full vector search capability:
# pip install open-clip-torch torch numpy
```

## Validation Scenarios

### Scenario 1: Basic text search

```bash
albumind search "beach" --db albumind.db
```

**Expected output**: Photos with "beach" in caption, tags, or scene.
Results sorted by relevance with match scores.

**Pass conditions**:
- Exit code 0
- Results displayed in tabular format
- Each result shows: file name, caption_short, scene, tags, score
- Results from text matching only (fast, under 500ms)

---

### Scenario 2: Search with no results

```bash
albumind search "zzz_nonexistent_xyz" --db albumind.db
```

**Expected output**: "未找到匹配的照片。建议尝试其他关键词..."

**Pass conditions**:
- Exit code 0
- Friendly "no results" message with suggestions
- No crash or error trace

---

### Scenario 3: Single photo match

```bash
albumind search "sunset" --db albumind.db --limit 5
```

**Expected output**: If only one photo matches "sunset", single result shown prominently.

**Pass conditions**:
- Only 1 result displayed
- Score shown
- Can open by entering "1"

---

### Scenario 4: Force vector search

```bash
albumind search "看起来很累" --db albumind.db --vector
```

**Expected output**: Uses CLIP vector similarity to find visually related photos.

**Pass conditions**:
- Search type shown as "vector" or "combined"
- Results include photos with no direct text match to the query
- Requires CLIP model installed (otherwise shows warning)

---

### Scenario 5: Open photo from results

```bash
albumind search "beach" --db albumind.db
# Enter "1" when prompted
```

**Expected outcome**: The first photo opens in the system image viewer.

**Pass conditions**:
- `xdg-open` (Linux), `open` (macOS), or `start` (Windows) is called
- Photo viewer opens with the correct file

---

### Scenario 6: Missing database

```bash
albumind search "test" --db /path/to/nonexistent.db
```

**Expected output**: Error message with instructions to run `albumind index`.

**Pass conditions**:
- Exit code 2
- Clear error message telling user what to do

---

### Scenario 7: Search without CLIP

```bash
# Temporarily verify CLI works without torch
albumind search "beach" --db albumind.db
```

**Expected output**: If CLIP not installed, a warning is shown, but text search still works and returns results.

**Pass conditions**:
- Warning: "CLIP 模型未安装，仅支持文本搜索"
- Results still returned from FTS5 text matching
- Exit code 0
