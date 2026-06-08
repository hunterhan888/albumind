# Contracts: 语义搜索增强

## API Endpoints (New & Modified)

### `GET /api/photos` — Paginated Photo Gallery (NEW)

**Request**:

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `page` | int | 1 | Page number (1-indexed) |
| `page_size` | int | 20 | Photos per page (max: 100) |

**Response 200**:

```json
{
  "page": 1,
  "page_size": 20,
  "total": 45,
  "total_pages": 3,
  "photos": [
    {
      "id": 1,
      "file_name": "beach_sunset.jpg",
      "photo_url": "/api/photos/test_photos/beach_sunset.jpg",
      "caption_short": "沙滩日落",
      "scene": "户外"
    }
  ]
}
```

### `GET /api/search` — Enhanced Response (MODIFIED)

Added `matched_fields` to each result for explainability.

```json
{
  "query": "花",
  "total": 3,
  "duration_ms": 15,
  "search_type": "text",
  "results": [
    {
      "rank": 1,
      "file_name": "portrait.jpg",
      "photo_url": "/api/photos/...",
      "caption_short": "女孩头戴鲜花",
      "scene": "户外",
      "tags": ["人像", "花"],
      "score": 92,
      "search_type": "text",
      "matched_fields": ["文本匹配: 花"]
    }
  ]
}
```
