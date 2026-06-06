# Contracts: 搜索 CLI (Search CLI)

## CLI Contract

### Command: `albumind search`

```
Usage: albumind search [OPTIONS] <query>

Search indexed photos using natural language.

Options:
  --db PATH              SQLite database path
                         (default: ./albumind.db)
  --limit INT            Maximum results to return
                         (default: 50, max: 200)
  --threshold INT        Minimum text matches to skip vector search
                         (default: 3)
  --vector               Force vector search (skip text search)
  --llm                  Force LLM-assisted search
                         (requires 2 consecutive unsatisfactory searches
                          per Principle IV)
  --verbose, -v          Show detailed debug output
  --help                 Show this message and exit

Exit codes:
  0  — Search completed successfully (0 or more results found)
  1  — Search completed with errors (e.g., missing database)
  2  — Configuration error (invalid path, missing dependencies)
```

### Command: `albumind search --help` (example output)

```
Usage: albumind search [OPTIONS] QUERY

  Search indexed photos using natural language.

  Examples:
    albumind search "beach sunset"
    albumind search --db ~/photos/albumind.db "birthday party"
    albumind search --limit 10 "mountain hiking"

Options:
  --db PATH              Database path (default: ./albumind.db)
  --limit INT            Max results (default: 50)
  --threshold INT        Text match threshold for vector fallback
  --vector               Force vector search
  --help                 Show this message and exit
```

### Output Format: `albumind search`

Standard output for successful search:

```
搜索结果 "beach sunset" (找到 3 张照片, 12ms)
───┬──────────────────────┬──────────────────────────┬──────────┬──────────┬──────
 # │ 文件名               │ 描述                     │ 场景     │ 标签     │ 匹配度
───┼──────────────────────┼──────────────────────────┼──────────┼──────────┼──────
 1 │ beach_sunset.jpg     │ Sunset at the beach...   │ outdoor  │ beach    │ 95%
 2 │ family_beach.jpg     │ Family playing...        │ outdoor  │ beach    │ 87%
 3 │ sand_castle.jpg      │ Kids building sand...    │ outdoor  │ beach    │ 72%
───┴──────────────────────┴──────────────────────────┴──────────┴──────────┴──────
输入照片编号打开 (0 = 退出): 1
```

When no results found:

```
搜索结果 "purple elephant" (找到 0 张照片)
未找到匹配的照片。
建议尝试其他关键词，或使用 --vector 启用语义搜索。
```

When database doesn't exist:

```
错误: 数据库文件 "/path/to/albumind.db" 不存在。
请先运行 `albumind index` 创建索引数据库。
```

When CLIP not installed (vector search unavailable):

```
警告: CLIP 模型未安装 (缺少 open-clip-torch)，仅支持文本搜索。
安装方法: pip install open-clip-torch torch
```

### Interaction: Open Photo

After search results are displayed, the CLI enters interactive mode:

```
输入照片编号打开 (0 = 退出): 1
```

- User inputs a number (1-N) → opens the corresponding photo using system viewer
  - Linux: `xdg-open <file_path>`
  - macOS: `open <file_path>`
  - Windows: `start <file_path>`
- User inputs 0 → exits

## Search Engine Contract

### `SearchEngine` Class

```python
class SearchResult:
    rank: int
    file_path: str
    file_name: str
    caption_short: str
    scene: str
    tags: list[str]
    score: float  # 0.0 - 1.0
    matched_fields: list[str]

class SearchEngine:
    def __init__(self, db_path: str)
    
    def search(self, query: str, limit: int = 50,
               threshold: int = 3, force_vector: bool = False,
               force_llm: bool = False) -> SearchResults
    
    def open_photo(self, file_path: str) -> bool
```

### Search Algorithm

```
search(query):
  1. Sanitize query (strip, truncate 200 chars)
  2. Level 1: FTS5 text search on photos_fts
     - Match against caption_short, caption_long, tags, scene, main_subjects
     - Sort by BM25 rank
     - If results >= threshold AND not force_vector → return text results
  
  3. Level 2: CLIP vector search
     If text results < threshold OR force_vector:
       a. Compute query embedding via CLIP text encoder
       b. If text results exist → re-rank text candidate set by vector similarity
       c. If text results = 0 → full corpus vector search
       d. Normalize scores to 0-100%
       e. Return combined results sorted by score
  
  4. Level 3: LLM fallback (P3, only if force_llm=True AND 2 prior failures logged)
     a. Log deliberate LLM fallback
     b. Send query to LLM for reinterpretation
     c. Use LLM-generated keywords for re-search
     d. Return results with "LLM-assisted" label
```

**Key rules**:
- Vector search NEVER runs on full corpus if text results exist (Principle III)
- LLM fallback MUST be explicitly logged before use (Principle IV)
- All scores normalized to 0-100% for consistent display
