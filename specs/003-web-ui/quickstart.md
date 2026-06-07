# Quickstart: Web UI

Validate the web search interface end-to-end.

## Prerequisites

- Phase 2 installed and working (`albumind search` works in CLI)
- A database with indexed photos (run `albumind index` first)
- Modern browser (Chrome/Edge recommended for voice input)

## Setup

```bash
# Activate virtual environment
source .venv/bin/activate

# Install FastAPI + uvicorn
pip install fastapi uvicorn
```

## Run

```bash
# Start the web server
PYTHONPATH=src python -m albumind.web.server
```

Or after installing: `albumind web`

Open: **http://localhost:8000**

## Validation Scenarios

### Scenario 1: Basic search

1. Open http://localhost:8000
2. Type "海滩" in the search box
3. Press Enter or click 搜索

**Expected**: Photo thumbnails appear in a grid with captions and scores.

---

### Scenario 2: Voice search

1. Click the 🎤 microphone button
2. Allow microphone permission if prompted
3. Say "日落" or "sunset"
4. Wait for transcription to appear and auto-search

**Expected**: Spoken query appears in the search box, search auto-executes, results display.

---

### Scenario 3: Photo preview

1. Search for something with results
2. Click any photo thumbnail

**Expected**: A large photo overlay appears with the image, caption, scene, tags, and score.

---

### Scenario 4: Empty search

1. Clear the search box
2. Click 搜索

**Expected**: No API call made, or helpful message asking to type a query.

---

### Scenario 5: No results

1. Search for "zzz_nonexistent_xyz"

**Expected**: "未找到匹配的照片" message with suggestions.
