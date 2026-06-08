# Data Model: DeepSeek LLM Search & Enhanced Annotation

No new database tables or schema changes. All additions are in Python config types and API response models.

## SearchConfig (config.py)

```python
@dataclass
class SearchConfig:
    """Search-related configuration."""
    deepseek_api_key: Optional[str] = None
    deepseek_model: str = "deepseek/deepseek-v4-flash"
    deepseek_base_url: str = "https://api.deepseek.com"
```

Fits into `AppConfig`:
```python
class AppConfig(BaseModel):
    llm: LLMConfig = ...
    indexing: IndexingConfig = ...
    voice: VoiceConfig = ...
    search: SearchConfig = Field(default_factory=SearchConfig)  # NEW
```

## DeepSeekLLMSearchResult

```python
@dataclass
class DeepSeekLLMSearchResult:
    """A single photo matched by DeepSeek semantic search."""
    photo_id: int
    file_path: str
    file_name: str
    caption_short: str
    relevance_score: float  # 0.0 - 1.0
    explanation: str
```

## /api/search/llm Response

```json
{
  "query": "帅哥",
  "total": 5,
  "duration_ms": 3450,
  "results": [
    {
      "id": 42,
      "file_name": "IMG_001.jpg",
      "photo_url": "/api/photos/...",
      "caption_short": "中年男子在公园跑步",
      "explanation": "照片中有1位中年男性，符合'帅哥'的描述",
      "relevance_score": 0.92
    }
  ]
}
```

## Existing Database Schema (unchanged)

The `photos` table in SQLite remains unchanged. DeepSeek search reads existing fields:

| Field | Usage in LLM Search |
|-------|---------------------|
| `caption_short` | Sent to DeepSeek (truncated to 100 chars) |
| `caption_long` | Sent to DeepSeek (truncated to 200 chars) |
| `tags` | Sent to DeepSeek (limited to 8 tags) |
| `scene` | Sent to DeepSeek |
| `main_subjects` | Sent to DeepSeek |
| `activities` | Sent to DeepSeek |
| `people_count` | Sent to DeepSeek |
| `id`, `file_path` | Used for response construction |
