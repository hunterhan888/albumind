"""LLM annotation abstraction layer.

Defines the Annotator Protocol interface, Annotation model,
AnnotationError exception, and utility functions.
"""

import json
import logging
import time
from typing import Optional, Protocol, runtime_checkable

from pydantic import BaseModel, Field, field_validator

logger = logging.getLogger(__name__)


class Annotation(BaseModel):
    """Structured LLM-generated metadata for a single photo."""

    caption_short: str = Field(
        ..., description="One-line summary (≤15 words)"
    )
    caption_long: str = Field(
        ..., description="Detailed description (2-4 sentences)"
    )
    scene: str = Field(..., description="Scene classification")
    tags: list[str] = Field(
        ..., description="Semantic tags (6-18 items)"
    )
    main_subjects: list[str] = Field(
        ..., description="Main subjects in photo"
    )
    activities: list[str] = Field(
        ..., description="Activities being performed"
    )
    style_labels: list[str] = Field(
        ..., description="Style tags (screenshot, B&W, HDR, ...)"
    )
    quality_flags: list[str] = Field(
        ..., description="Quality issues (blurry, overexposed, ...)"
    )
    people_count: int = Field(
        ..., ge=0, description="Number of people detected"
    )

    @field_validator("caption_short")
    @classmethod
    def caption_short_length(cls, v: str) -> str:
        words = v.split()
        if len(words) > 15:
            raise ValueError(
                f"caption_short must be ≤15 words, got {len(words)}"
            )
        return v

    @field_validator("tags")
    @classmethod
    def tag_count(cls, v: list[str]) -> list[str]:
        if len(v) < 3:
            raise ValueError(
                f"tags must have at least 3 items, got {len(v)}"
            )
        if len(v) > 25:
            # Truncate to 25 with a warning, don't fail
            import logging
            logging.getLogger(__name__).warning(
                "tags truncated from %d to 25 items", len(v)
            )
            return v[:25]
        return v


class AnnotationError(Exception):
    """Raised when an LLM annotation call fails."""

    def __init__(
        self,
        message: str,
        provider: str = "unknown",
        retryable: bool = True,
    ):
        self.provider = provider
        self.retryable = retryable
        super().__init__(f"[{provider}] {message}")


class AnnotationPrompt:
    """Builds the annotation prompt for multimodal LLMs."""

    SYSTEM_PROMPT = (
        "你是照片标注助手。分析照片并用中文输出，"
        "只输出有效的 JSON，不要包含 markdown 格式或代码块。"
        "\n\n描述人物时："
        "\n- 描述外貌（年龄、性别、服装风格、显著特征）"
        "\n- 描述活动和表情"
        "\n- 使用人类自然语言：'中年男子在公园晨跑' 而非 '人物'"
        "\n- 适当使用'帅哥'、'老人'、'小孩'、'情侣'等日常词汇"
        "\n\n所有描述："
        "\n- 使用自然口语化的中文"
        "\n- 具体：'红色郁金香花海' 而非 '花'"
        "\n- 包含有助于搜索的上下文（时间、天气、氛围）"
    )

    USER_PROMPT = """用中文描述这张照片。输出一个 JSON 对象，字段如下：
{{
  "caption_short": "一句话摘要（≤15字）",
  "caption_long": "2-4句详细描述",
  "scene": "场景分类（如：户外/室内/街道/办公室/厨房/公园等）",
  "tags": ["6-18个语义标签"],
  "main_subjects": ["照片中的主要主体"],
  "activities": ["正在进行的活动"],
  "style_labels": ["风格标签（如：截图、黑白、HDR、人像等）"],
  "quality_flags": ["质量问题（如：模糊、过曝、欠曝等）"],
  "people_count": <检测到的人数（没有则为0）>
}}"""


def parse_annotation_response(
    content: str, provider: str = "unknown"
) -> Annotation:
    """Parse LLM response JSON into an Annotation object.

    Args:
        content: Raw JSON string from the LLM.
        provider: Provider name for error reporting.

    Returns:
        Parsed Annotation.

    Raises:
        AnnotationError: If JSON parsing or validation fails.
    """
    content = content.strip()
    if content.startswith("```"):
        lines = content.split("\n")
        if len(lines) > 2:
            content = "\n".join(lines[1:-1])
        else:
            content = content.replace("```json", "").replace("```", "")
        content = content.strip()

    try:
        data = json.loads(content)
    except json.JSONDecodeError as e:
        raise AnnotationError(
            f"Invalid JSON response: {e}. Raw: {content[:200]}",
            provider=provider,
            retryable=True,
        )

    try:
        return Annotation(**data)
    except Exception as e:
        raise AnnotationError(
            f"Validation failed: {e}. Data: {data}",
            provider=provider,
            retryable=False,
        )


@runtime_checkable
class Annotator(Protocol):
    """Provider-agnostic annotation interface."""

    provider_name: str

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


def _encode_image_base64(image_path: str) -> str:
    """Read an image file and encode it as base64."""
    import base64

    with open(image_path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


def retry_with_backoff(
    fn,
    max_retries: int = 3,
    base_delay: float = 2.0,
    backoff_factor: float = 2.0,
) -> Annotation:
    """Execute a function with exponential backoff retry.

    Args:
        fn: Function to execute.
        max_retries: Maximum number of retry attempts.
        base_delay: Base delay in seconds.
        backoff_factor: Multiplier for each retry.

    Returns:
        The function's return value.

    Raises:
        AnnotationError: If all retries fail.
    """
    last_error = None
    for attempt in range(1, max_retries + 1):
        try:
            return fn()
        except AnnotationError as e:
            if not e.retryable:
                raise
            last_error = e
            if attempt < max_retries:
                delay = base_delay * (backoff_factor ** (attempt - 1))
                logger.warning(
                    "Annotation attempt %d/%d failed: %s. "
                    "Retrying in %.1fs...",
                    attempt,
                    max_retries,
                    e,
                    delay,
                )
                time.sleep(delay)
    raise AnnotationError(
        f"All {max_retries} retry attempts failed. "
        f"Last error: {last_error}",
        retryable=False,
    )
