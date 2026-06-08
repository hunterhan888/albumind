# API Contract: DeepSeek Semantic Search

## POST /api/search/llm

Initiates a semantic search using DeepSeek V4 Flash. Sends all photo metadata to DeepSeek for AI-powered relevance ranking.

### Request

```json
{
  "q": "帅哥",
  "limit": 20
}
```

| Field | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| `q` | string | Yes | — | Natural language search query |
| `limit` | int | No | 20 | Maximum results to return |

### Success Response (200)

```json
{
  "query": "帅哥",
  "total": 5,
  "duration_ms": 3450,
  "search_type": "llm",
  "results": [
    {
      "id": 42,
      "file_name": "IMG_001.jpg",
      "photo_url": "/api/photos/IMG_001.jpg",
      "caption_short": "中年男子在公园跑步",
      "explanation": "照片中有1位中年男性，穿着运动服跑步，符合'帅哥'的描述",
      "relevance_score": 0.92
    }
  ]
}
```

### Error Responses

| Status | Condition | Body |
|--------|-----------|------|
| 400 | Empty query | `{"detail": "Query parameter 'q' is required"}` |
| 501 | API key not configured | `{"detail": "DeepSeek API key not configured. Add [search] section to albumind.toml"}` |
| 502 | DeepSeek API failure | `{"detail": "DeepSeek search failed: <error message>"}` |
| 503 | Database not found | `{"detail": "Database not found"}` |

### DeepSeek API Integration

**API endpoint**: `https://api.deepseek.com/chat/completions`
**Model**: `deepseek-v4-flash`
**Auth**: `Authorization: Bearer <deepseek_api_key>`
**Format**: OpenAI-compatible chat completions API

### DeepSeek LLM Prompt Specification

The following prompt template is sent to DeepSeek V4 Flash:

```
You are a photo search assistant. A user searched for: "{query}"

Given the following photos, rank them by relevance to the search query.
Consider caption, tags, scene, subjects, activities, and people count.

Return ONLY a valid JSON array. No markdown, no explanation outside the JSON.

Each item in the array must have:
  "photo_id": int,
  "relevance_score": float (0.0 to 1.0),
  "explanation": string (one short sentence in Chinese)

Photos:
[
  {"photo_id": 1, "caption_short": "...", "tags": [...], "scene": "...", "subjects": [...], "activities": [...], "people": 1},
  ...
]
```

### Implementation Notes

- All photo data sent in a single API call (fits within 128K context window)
- `caption_long` truncated to 200 chars to save tokens
- Tags limited to 8 per photo
- Request uses `response_format: {"type": "json_object"}` for reliable JSON parsing
- Response parsed from JSON array returned by DeepSeek
- Results sorted by `relevance_score` descending
- Falls back to text search if DeepSeek API fails
