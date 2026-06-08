# Quickstart: 语义搜索增强

Validate the photo gallery and search result display features.

## Prerequisites

- Phase 3 Web UI installed and working
- 45 indexed photos in `albumind.db`

## Run

```bash
cd ~/code/albumind
PYTHONPATH=src python -m albumind.web.server
```

Open **http://localhost:8000**

## Validation Scenarios

### Scenario 1: Photo Gallery

1. Open http://localhost:8000

**Expected**: First 20 photos shown in a grid below search box. "加载更多" button at bottom.

---

### Scenario 2: Gallery Pagination

1. Click "加载更多"

**Expected**: Next 20 photos load without page reload. Button disappears when all photos loaded.

---

### Scenario 3: Search Result Labels

1. Search for "花" or "健身"

**Expected**: Each result shows a label indicating which keywords matched (e.g., "文本匹配: 花").
