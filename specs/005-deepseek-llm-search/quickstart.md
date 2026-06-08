# Quickstart: DeepSeek LLM Search & Enhanced Annotation

## Prerequisites

- Existing albumind project with indexed photos (`albumind.db` exists)
- DeepSeek API key via OpenRouter
- Python 3.10+ with project dependencies installed

## Setup

### 1. Configure DeepSeek API Key

Add to `albumind.toml`:

```toml
[search]
deepseek_api_key = "sk-or-v1-..."  # Your OpenRouter API key (same as [llm.providers.qwen] key)
deepseek_model = "deepseek/deepseek-v4-flash"
```

### 2. Start the Server

```bash
cd ~/code/albumind
PYTHONPATH=src python -m albumind.web.server
```

## Validation Scenarios

### Scenario A: DeepSeek Search Toggle

1. Open browser to `http://localhost:8000`
2. Verify the "DeepSeek AI搜索" toggle switch is visible below search box, default OFF
3. Search "帅哥" with toggle OFF → see text search results (likely empty or irrelevant)
4. Toggle ON → the button should change appearance (color/badge)
5. Search "帅哥" again → results should include photos of people with explanations
6. Each result card should show a reason like "包含人物: 中年男性"

**Expected outcome**: Semantic queries that fail with text search succeed with toggle ON

### Scenario B: Graceful Degradation

1. Remove `deepseek_api_key` from `albumind.toml` (or set to empty)
2. Restart server
3. Verify toggle is disabled/ grayed out with tooltip "请配置DeepSeek API key"
4. Add the key back, restart
5. Toggle should become active again

**Expected outcome**: System handles missing API key gracefully

### Scenario C: Enhanced Annotation Quality

1. Re-index photos with improved prompt:
   ```bash
   cd ~/code/albumind
   PYTHONPATH=src python -m albumind.main index --force
   ```
2. After indexing completes, check a few photo annotations in the web UI preview modal
3. Verify that human descriptions are more specific (e.g., "戴眼镜的中年男子" instead of "人物")
4. Search "帅哥" with toggle OFF → if annotations now contain more human terms, text search itself may improve

**Expected outcome**: New annotations are more natural and human-centric

### Scenario D: API Fallback

1. Toggle ON, search any query
2. While the request is in-flight, disconnect network
3. Verify the UI shows text search results as fallback with an error notice

**Expected outcome**: DeepSeek API failure does NOT break the UI
