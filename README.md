# Albumind — 让相册听懂人话

自然语言照片搜索工具。扫描照片目录，提取 EXIF 元数据，通过多模态 LLM 生成结构化标注（场景、标签、主体、活动等），生成 CLIP 嵌入向量，并存储在 SQLite 中。

## 快速开始

```bash
# 创建并激活虚拟环境
uv venv
source .venv/bin/activate

# 安装依赖（可选 HEIC 支持）
uv pip install -e ".[dev]"
uv pip install -e ".[heic]"  # HEIC/HEIF 支持（可选）

# 设置 API Key（默认使用 Qwen/OpenRouter）
export OPENROUTER_API_KEY="sk-..."

# 或者使用其他 Provider
# export MOONSHOT_API_KEY="sk-..."  # Kimi
# export MINIMAX_API_KEY="sk-..."   # MiniMax

# 扫描照片（试运行 — 不调用 LLM，不写入数据库）
albumind index --dry-run test_photos/

# 完整索引
albumind index --db albumind.db test_photos/

# 查看索引状态
albumind status --db albumind.db test_photos/
```

## CLI 命令

### `albumind index`

```text
Usage: albumind index [OPTIONS] SOURCE_DIR

Options:
  --db PATH              SQLite 数据库路径（默认: ./albumind.db）
  --provider TEXT        LLM provider（qwen, kimi, minimax, local; 默认: qwen）
  --model TEXT           模型名称（provider 默认值）
  --batch-size INT       并发数（默认: 1, 最大: 5）
  --force                强制重新索引所有照片
  --dry-run              试运行，不调用 LLM，不写入数据库
  -v, --verbose          详细日志
```

### `albumind status`

```text
Usage: albumind status [OPTIONS] SOURCE_DIR

Options:
  --db PATH  数据库路径（默认: ./albumind.db）

Output:
  Total photos:        150
  Indexed:             120
  Pending:             20
  Failed:              8
  Stale:               2
  Last indexed:        2026-06-05 14:30:22
```

## 支持的 Provider

| Provider | 模型 | API Key | 类型 |
|----------|------|---------|------|
| **Qwen** (默认) ⭐ | `qwen/qwen3-vl-8b-instruct` | `OPENROUTER_API_KEY` | 云端 (OpenRouter) |
| Kimi | `kimi-k2.6` | `MOONSHOT_API_KEY` | 云端 (Moonshot) |
| MiniMax | `MiniMax-VL-01` | `MINIMAX_API_KEY` | 云端 |
| Local | `qwen2-vl:7b` | 无需 | 本地 (Ollama) |

## 配置

通过 `~/.config/albumind/config.toml` 或 `./albumind.toml` 配置：

```toml
[llm]
default_provider = "qwen"

[llm.providers.qwen]
api_key = "${OPENROUTER_API_KEY}"
model = "qwen/qwen3-vl-8b-instruct"
base_url = "https://openrouter.ai/api/v1"

[indexing]
batch_size = 1
db_path = "./albumind.db"
```

## 项目结构

```
src/albumind/
├── __init__.py
├── main.py              # CLI 入口（click）
├── scanner.py           # 目录扫描 + 文件完整性校验
├── exif.py              # EXIF 元数据提取
├── annotator/           # LLM 标注抽象层
│   ├── __init__.py      #   Annotator Protocol + Annotation 模型
│   └── providers/       #   LLM Provider 实现
│       ├── qwen.py      #     默认: Qwen (DashScope)
│       ├── kimi.py      #     Kimi (Moonshot)
│       ├── minimax.py   #     MiniMax
│       └── local.py     #     本地 (Ollama)
├── embedding.py         # CLIP 嵌入生成
├── storage.py           # SQLite 存储层
├── models.py            # Pydantic 数据模型
├── config.py            # 配置管理
└── progress.py          # 进度显示

tests/                   # 测试
test_photos/             # 测试用照片
```

## 注意事项

- **运行时添加照片**：v1 不支持在索引运行时检测新文件，需要重启索引
- **HEIC/HEIF 支持**：需要额外安装 `pillow-heif`
- **并行处理**：批处理大小默认 1，最大 5，受 API 速率限制影响
- **Local Provider**：需要先安装 Ollama 并下载模型

## Web 界面

```bash
# 启动 Web 服务器
PYTHONPATH=src python -m albumind.web.server
```

打开 **http://localhost:8000** 即可搜索照片。

### 功能
- 🔍 自然语言搜索（文本输入）
- 🎤 语音输入（Chrome/Edge 浏览器）
- 🖼️ 照片缩略图网格展示
- 🔎 点击缩略图查看大图和元数据
- 💡 示例搜索建议一键点击

## 项目结构

```
src/albumind/
├── main.py              # CLI 入口
├── scanner.py           # 目录扫描 + 文件完整性校验
├── exif.py              # EXIF 元数据提取
├── annotator/           # LLM 标注抽象层
│   └── providers/       #   Provider 实现 (Qwen, Kimi, MiniMax, Local)
├── embedding.py         # CLIP 嵌入生成
├── storage.py           # SQLite 存储层
├── models.py            # Pydantic 数据模型
├── config.py            # 配置管理
├── search.py            # 搜索引擎 (FTS5 + CLIP 向量)
├── progress.py          # 进度显示
└── web/                 # Web 界面
    ├── server.py        # FastAPI 后端
    └── static/          # 前端文件
        ├── index.html
        ├── style.css
        └── app.js

tests/                   # 测试 (17 个)
test_photos/             # 测试用照片
```

## 许可证

MIT
