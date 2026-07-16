# Albumind — 让相册听懂人话

自然语言照片搜索工具，Web 界面开箱即用。支持全文搜索、CLIP 向量搜索和 LLM 语义搜索。

照片索引时自动调用视觉大模型生成中文描述、场景、标签等结构化元数据。

图片视觉模型使用 qwen3-vl-8b-instruct。

语义搜索使用 DeepSeek LLM API。

本项目为 Vibe Coding 项目。

## 界面预览

| 首页照片流 | 照片详情与元数据 | 自然语言搜索 |
|:--:|:--:|:--:|
| ![首页照片流](docs/screenshots/screenshot-01.png) | ![照片详情与元数据](docs/screenshots/screenshot-02.png) | ![自然语言搜索](docs/screenshots/screenshot-03.png) |

## 快速开始

### 1. 安装依赖

```bash
git clone https://github.com/hunterhan888/albumind.git
cd albumind
python -m venv .venv && source .venv/bin/activate
pip install -e .
```

### 2. 配置 API Key

复制配置模板并填入你的 API key：

```bash
cp albumind.toml.example albumind.toml
```

编辑 `albumind.toml` 填入你的 key 。

需要两个 API key：

| Key | 用途 | 
|-----|------|
| 视觉模型 API Key（如 OpenRouter） | 图片识别（Qwen VL 视觉模型） |
| DeepSeek API Key | LLM 语义搜索（可选） |
> DeepSeek key 也可通过环境变量设置：`export DEEPSEEK_API_KEY="sk-..."`

### 3. 启动

```bash
PYTHONPATH=src python -m albumind.web.server
```

打开 http://localhost:8110 ，点击「🔄 刷新照片」按钮扫描照片文件夹并调用 AI 生成描述。

## 使用方法

- 把照片放到配置的图片目录
- 点击「🔄 刷新照片」按钮扫描新增照片（每张照片会调一次视觉 LLM，图片多时稍等）
- 搜索框输入自然语言进行查询
- 可开启「DeepSeek AI搜索」获得更精准的语义匹配


### 三种搜索模式

| 模式 | 触发条件 | 说明 |
|------|---------|------|
| 文本搜索 | 默认 | FTS5 全文搜索 + CJK 分字匹配，毫秒级 |
| 向量搜索 | 文本匹配不足 | CLIP 嵌入向量语义搜索（需安装 open-clip-torch） |
| LLM 搜索 | 手动切换 | DeepSeek 深度语义理解 |

## 已知限制

- 仅支持 JPEG/PNG/WebP/HEIC 格式
- HEIC 需额外安装：`pip install -e ".[heic]"`
- 向量搜索需额外安装 `open-clip-torch`


## 测试图片

`test_photos/` 中的部分图片来自以下开源项目：

| 文件 | 来源 | 许可 |
|------|------|------|
| `canon_40d.jpg` | [ianare/exif-samples](https://github.com/ianare/exif-samples) | MIT |
| `canon_s40.jpg` | [ianare/exif-samples](https://github.com/ianare/exif-samples) | MIT |
| `long_desc.jpg` | [ianare/exif-samples](https://github.com/ianare/exif-samples) | MIT |
| `nikon_gps.jpg` | [ianare/exif-samples](https://github.com/ianare/exif-samples) | MIT |
| `hopper.jpg` | [python-pillow/Pillow](https://github.com/python-pillow/Pillow) | Historical |

## 许可证

MIT
