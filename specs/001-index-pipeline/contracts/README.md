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
- API base: `https://dashscope.aliyuncs.com/compatible-mode/v1` (OpenAI-compatible)
- Auth: `DASHSCOPE_API_KEY` env var
- Model: `qwen3-vl-plus` (or configurable)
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
System: You are a photo annotation assistant. Analyze the photo and output
valid JSON only, with no markdown formatting or code fences.

User: [image]
Describe this photo. Output a JSON object with exactly these fields:
{
  "caption_short": "one-line summary (≤15 words)",
  "caption_long": "2-4 sentence detailed description",
  "scene": "scene classification (e.g., outdoor/indoor/street/office/kitchen)",
  "tags": ["6-18 semantic tags"],
  "main_subjects": ["main subjects in the photo"],
  "activities": ["activities being performed"],
  "style_labels": ["style tags (e.g., screenshot, B&W, HDR, portrait)"],
  "quality_flags": ["quality issues (e.g., blurry, overexposed, underexposed)"],
  "people_count": <integer number of people detected (0 if none)>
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
api_key = "${DASHSCOPE_API_KEY}"  # Env var substitution
model = "qwen3-vl-plus"
base_url = "https://dashscope.aliyuncs.com/compatible-mode/v1"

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
