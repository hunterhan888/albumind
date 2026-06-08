# Research: DeepSeek LLM Search & Enhanced Annotation

## 1. DeepSeek V4 Flash Direct API

**Decision**: Call DeepSeek API directly (not via OpenRouter). User provided a dedicated DeepSeek API key.

**Rationale**: DeepSeek provides its own OpenAI-compatible API endpoint. Direct access is:
- Simpler (no intermediary)
- Potentially faster (no extra hop)
- Cheaper (no OpenRouter markup)
- Same httpx-based integration pattern

**API details**:
- Base URL: `https://api.deepseek.com`
- Endpoint: `https://api.deepseek.com/chat/completions`
- Auth: `Authorization: Bearer <deepseek_api_key>`
- Model: `deepseek-v4-flash`
- Context window: 128K tokens
- Pricing: ~$0.02/M input tokens
- OpenAI-compatible format
- Recommended temperature for ranking: 0.1-0.3
- JSON mode supported via `response_format: {"type": "json_object"}`

**Prompt design for photo ranking**:

The prompt sends ALL photos' structured metadata as a JSON array and asks DeepSeek to rank them:

```
You are a photo search assistant. Rank the following photos by relevance to the user's search query.

User query: "{query}"

For each photo, analyze its metadata and return a relevance score (0.0-1.0) and a brief explanation.

Photos:
[
  {"id": 1, "caption_short": "...", "tags": [...], "scene": "...", ...},
  ...
]

Return ONLY a JSON array of objects with fields: photo_id, relevance_score, explanation
```

**Risk**: With 200+ photos, the prompt may exceed token limits if each photo's metadata is too verbose. Mitigation: truncate `caption_long` to 100 chars, `caption_short` to 50 chars, and limit tags to 8 per photo. Estimated 100 tokens per photo × 200 = 20K tokens — well within 128K limit.

## 2. Enhanced Annotation Prompt Design

**Decision**: Modify the Qwen annotator prompt to add human-centric description requirements.

**Current prompt** (in `annotator/providers/qwen.py`):
The current system prompt asks for JSON output with caption, tags, scene, etc. but doesn't emphasize:
- Human descriptions (appearance, expression, activity)
- Natural language that matches how humans search
- Specificity (e.g., "晨跑的中年男子" instead of "人")

**Improved prompt additions**:
```
When describing people:
- Describe their appearance (age, gender, clothing style, notable features)
- Describe their activity and expression
- Use natural human language, e.g., "中年男子在公园晨跑" not just "人物"
- Use specific terms like "帅哥", "老人", "小孩", "情侣" when appropriate

For all photos:
- Use natural, conversational Chinese that matches how people describe photos
- Be specific: "红色郁金香花海" not "花", "高楼外墙清洗作业" not "建筑"
- Include context that helps search (time of day, weather, mood)
```

**Risk/Consideration**:
- More detailed prompts may increase token usage per photo (cost increase during indexing). Estimated +20-30% tokens.
- Qwen3-VL-8B can handle the more detailed prompt without quality degradation.
- Re-indexing requires running `albumind index --force` which re-annotates all photos.

## 3. API Contract Design

**Decision**: `/api/search/llm` endpoint with the same response structure as `/api/search`, plus explanations.

**Request**:
```json
{
  "q": "帅哥",
  "limit": 20
}
```

**Response**:
```json
{
  "query": "帅哥",
  "total": 5,
  "duration_ms": 3450.2,
  "search_type": "llm",
  "results": [
    {
      "id": 42,
      "file_name": "IMG_001.jpg",
      "photo_url": "/api/photos/...",
      "caption_short": "中年男子在公园跑步",
      "explanation": "照片中有1位中年男性，穿着运动服跑步，符合'帅哥'的描述",
      "relevance_score": 0.92
    }
  ]
}
```

## 4. DeepSeek API Key Configuration

**Decision**: Add to `albumind.toml` under `[search]` section, matching existing config patterns.

```toml
[search]
deepseek_api_key = "sk-or-v1-..."
deepseek_model = "deepseek/deepseek-v4-flash"
```

**Config model** (`config.py`):
```python
class SearchConfig(BaseModel):
    deepseek_api_key: Optional[str] = None
    deepseek_model: str = "deepseek/deepseek-v4-flash"
```

API key resolution follows the same pattern as `LLMProviderConfig`: check config value first, then fall back to environment variable `DEEPSEEK_API_KEY`.

## Alternatives Considered

### Alternative A: Batch ranking (multiple API calls)
Sending photos in batches of 50, then merging results. Rejected because:
- Higher latency (multiple round-trips)
- More complex merge logic
- Unnecessary — single call fits within 128K context

### Alternative B: CLIP vector search (revival)
Re-installing open-clip-torch in a better network environment. Rejected because:
- Network is still slow
- DeepSeek provides better semantic understanding
- User explicitly chose DeepSeek

### Alternative C: Pure frontend LLM call
Calling DeepSeek directly from browser JavaScript. Rejected because:
- API key would be exposed in browser
- CORS issues
- No server-side fallback control
