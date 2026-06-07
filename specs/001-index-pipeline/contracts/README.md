# Contracts: 标注管道 (Index Pipeline)

## LLM Provider Interface

### `Annotator` Protocol

```python
class Annotation(BaseModel):
    caption_short: str   # ≤15 words
    caption_long: str    # 2-4 sentences
    scene: str
    tags: list[str]      # 6-18 items
    main_subjects: list[str]
    activities: list[str]
    style_labels: list[str]
    quality_flags: list[str]
    people_count: int    # ≥ 0

class Annotator(Protocol):
    """Provider-agnostic annotation interface."""

    def annotate(self, image_path: str) -> Annotation:
        """Annotate a single photo.
        
        Args:
            image_path: Absolute path to the image file.
        
        Returns:
            Structured Annotation with all fields populated.
        
        Raises:
            AnnotationError: If the LLM call fails or returns invalid JSON.
        """
        ...
```

### Provider Implementations

**QwenProvider** (`src/annotator/providers/qwen.py`) ⭐ **Default**:
- API base: `https://openrouter.ai/api/v1` (OpenAI-compatible)
- Auth: `OPENROUTER_API_KEY` env var
- Model: `qwen/qwen3-vl-8b-instruct` (or configurable)
- Endpoint: `POST /v1/chat/completions` (OpenAI-compatible)
- Response format: OpenAI chat completion with JSON mode

**KimiProvider** (`src/annotator/providers/kimi.py`):
- API base: `https://api.moonshot.cn/v1`
- Auth: `MOONSHOT_API_KEY` env var
- Model: `kimi-k2.6` (or configurable, supports image input natively)
- Endpoint: `POST /v1/chat/completions` (OpenAI-compatible)
- Response format: OpenAI chat completion with JSON mode

**MiniMaxProvider** (`src/annotator/providers/minimax.py`):
- API base: `https://api.minimax.chat/v1`
- Auth: `MINIMAX_API_KEY` env var
- Model: `MiniMax-VL-01` (or configurable)
- Endpoint: `POST /v1/chat/completions` (OpenAI-compatible)
- Response format: OpenAI chat completion with JSON mode

**LocalProvider** (`src/annotator/providers/local.py` — future):
- Uses Ollama API (OpenAI-compatible)
- Model: `qwen2-vl:7b` or similar
- API base: `http://localhost:11434/v1`
- No API key required

### Annotation Prompt Contract

```
System: 你是照片标注助手。分析照片并用中文输出，
只输出有效的 JSON，不要包含 markdown 格式或代码块。

User: [image]
用中文描述这张照片。输出一个 JSON 对象，字段如下：
{
  "caption_short": "一句话摘要（≤15字）",
  "caption_long": "2-4句详细描述",
  "scene": "场景分类（如：户外/室内/街道/办公室/厨房/公园等）",
  "tags": ["6-18个语义标签"],
  "main_subjects": ["照片中的主要主体"],
  "activities": ["正在进行的活动"],
  "style_labels": ["风格标签（如：截图、黑白、HDR、人像等）"],
  "quality_flags": ["质量问题（如：模糊、过曝、欠曝等）"],
  "people_count": <检测到的人数（没有则为0）>
}
```

---

## CLI Contract

### Command: `albumind index`

```
Usage: albumind index [OPTIONS] <source_dir>

Index photos in SOURCE_DIR for natural language search.

Options:
  --db PATH              Output SQLite database path
                         (default: ./albumind.db)
  --provider TEXT        LLM provider name
                         (qwen, kimi, minimax, or local; default: qwen)
  --model TEXT           LLM model name
                         (default: provider-specific default)
  --batch-size INT       Concurrent annotation workers
                         (default: 1, max: 5)
  --force                Re-index all photos regardless of existing state
  --dry-run              Scan and show what would be indexed, don't annotate
  --help                 Show this message and exit

Exit codes:
  0  — All photos indexed successfully (or no new photos)
  1  — Some photos failed annotation
  2  — Configuration error (invalid path, missing API key, etc.)
```

### Command: `albumind status`

```
Usage: albumind status [OPTIONS] <source_dir>

Show indexing status for a directory.

Options:
  --db PATH  Database path (default: ./albumind.db)

Output (stdout):
  Total photos:         150
  Indexed:              120
  Pending:              20
  Failed:               8
  Stale:                2
  Last indexed:         2026-06-05 14:30:22
```

### Config File Contract

Location: `~/.config/albumind/config.toml` or `./albumind.toml`

```toml
[llm]
default_provider = "qwen"

[llm.providers.qwen]
api_key = "${OPENROUTER_API_KEY}"  # Env var substitution
model = "qwen/qwen3-vl-8b-instruct"
base_url = "https://openrouter.ai/api/v1"

[llm.providers.kimi]
api_key = "${MOONSHOT_API_KEY}"
model = "kimi-k2.6"
base_url = "https://api.moonshot.cn/v1"

[llm.providers.minimax]
api_key = "${MINIMAX_API_KEY}"
model = "MiniMax-VL-01"
base_url = "https://api.minimax.chat/v1"

[indexing]
batch_size = 1
db_path = "./albumind.db"
```

---

## Storage Contract

### Database: `photos` table

See [data-model.md](../data-model.md) for the full DDL.

**Key contracts**:
- `file_hash` is the unique key for deduplication
- `processing_state` drives resume/incremental logic
- `embedding` is 512 × float32 raw bytes (little-endian)
- JSON fields (`tags`, `main_subjects`, etc.) are stored as TEXT with
  `json_extract()` for queryability
