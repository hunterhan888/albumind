"""LLM-based photo annotation.

Sends images to a vision LLM (e.g. Qwen VL via OpenRouter) and
returns structured metadata: caption, scene, tags, subjects, etc.
"""

import base64
import json
import logging
from pathlib import Path
from typing import Optional

import httpx

from albumind.config import AppConfig, load_config
from albumind.models import Annotation

logger = logging.getLogger(__name__)

# Supported image MIME types
_MIME_MAP = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".heic": "image/heic",
    ".heif": "image/heif",
}

# Prompt for the vision LLM — asks for structured JSON output
_PROMPT = (
    "请分析这张照片，生成结构化的元数据描述。"
    "返回纯JSON对象（不要markdown代码块），包含以下字段：\n"
    "- caption_short: 一句话描述（中文，15字以内）\n"
    "- caption_long: 详细描述（中文，2-4句话）\n"
    '- scene: 场景分类（中文，如"户外风景"、"室内聚餐"、"城市街拍"）\n'
    "- tags: 语义标签数组（中文，6-18个）\n"
    '- main_subjects: 主要主体数组（中文，如"人"、"建筑"、"花朵"）\n'
    '- activities: 活动数组（中文，如"跑步"、"聚餐"、"拍照"）\n'
    '- style_labels: 风格标签数组（中文，如"黑白"、"HDR"、"胶片感"）\n'
    '- quality_flags: 质量标记数组（中文，如"模糊"、"过曝"）\n'
    "- people_count: 估计人数（整数）\n"
    "只返回JSON，不要其他文字。"
)


def _encode_image(file_path: str) -> tuple[str, str]:
    """Encode image file to base64 data URI.

    Returns (base64_string, mime_type).
    """
    ext = Path(file_path).suffix.lower()
    mime = _MIME_MAP.get(ext, "image/jpeg")
    with open(file_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("utf-8")
    return b64, mime


def annotate_photo(
    file_path: str,
    config: Optional[AppConfig] = None,
) -> Optional[Annotation]:
    """Send photo to vision LLM and get structured annotation.

    Args:
        file_path: Path to the image file.
        config: App config (loaded if None).

    Returns:
        Annotation object, or None if LLM not configured or call fails.
    """
    if config is None:
        config = load_config()

    provider_name = config.llm.default_provider
    if not provider_name:
        logger.warning("No default LLM provider configured")
        return None

    provider = config.llm.providers.get(provider_name)
    if not provider or not provider.api_key:
        logger.warning("LLM provider '%s' not configured or missing API key", provider_name)
        return None

    # Encode image
    try:
        b64, mime = _encode_image(file_path)
    except Exception as e:
        logger.error("Failed to encode image %s: %s", file_path, e)
        return None

    data_uri = f"data:{mime};base64,{b64}"

    # Build OpenRouter / OpenAI-compatible request
    payload = {
        "model": provider.model,
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": _PROMPT,
                    },
                    {
                        "type": "image_url",
                        "image_url": {"url": data_uri},
                    },
                ],
            }
        ],
        "max_tokens": 1024,
        "temperature": 0.3,
    }

    base_url = provider.base_url.rstrip("/")
    headers = {
        "Authorization": f"Bearer {provider.api_key}",
        "Content-Type": "application/json",
    }

    try:
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(
                f"{base_url}/chat/completions",
                headers=headers,
                json=payload,
            )

        if resp.status_code != 200:
            logger.error(
                "LLM API error: %d %s",
                resp.status_code,
                resp.text[:300],
            )
            return None

        result = resp.json()
        content = result["choices"][0]["message"]["content"]

        # Strip markdown code fences if present
        content = content.strip()
        if content.startswith("```"):
            lines = content.split("\n")
            if len(lines) > 2:
                content = "\n".join(lines[1:-1])
            content = content.strip()

        data = json.loads(content)

        # Build Annotation with validation
        return Annotation(
            caption_short=data.get("caption_short", ""),
            caption_long=data.get("caption_long", ""),
            scene=data.get("scene", ""),
            tags=data.get("tags", []),
            main_subjects=data.get("main_subjects", []),
            activities=data.get("activities", []),
            style_labels=data.get("style_labels", []),
            quality_flags=data.get("quality_flags", []),
            people_count=int(data.get("people_count", 0)),
        )

    except httpx.TimeoutException:
        logger.error("LLM API timeout for %s", file_path)
        return None
    except Exception as e:
        logger.error("Annotation failed for %s: %s", file_path, e)
        return None
