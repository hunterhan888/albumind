"""Qwen (DashScope) LLM provider for photo annotation.

Uses DashScope's OpenAI-compatible API endpoint for multimodal
image understanding.
"""

import logging
import os
from typing import Optional

import httpx

from albumind.annotator import (
    Annotation,
    AnnotationError,
    Annotator,
    AnnotationPrompt,
    _encode_image_base64,
    parse_annotation_response,
    retry_with_backoff,
)

logger = logging.getLogger(__name__)

# Default configuration
DEFAULT_BASE_URL = (
    "https://openrouter.ai/api/v1"
)
DEFAULT_MODEL = "qwen/qwen3-vl-8b-instruct"


class QwenProvider:
    """Qwen (DashScope) multimodal LLM provider.

    Uses DashScope's OpenAI-compatible chat completions API.
    Supports image input via base64-encoded data URIs.
    """

    provider_name = "qwen"

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: str = DEFAULT_MODEL,
        base_url: str = DEFAULT_BASE_URL,
    ):
        self.api_key = api_key or os.environ.get("OPENROUTER_API_KEY", "")
        if not self.api_key:
            raise ValueError(
                "OPENROUTER_API_KEY not set. "
                "Set the environment variable or configure it "
                "in albumind.toml."
            )
        self.model = model
        self.base_url = base_url.rstrip("/")

    def annotate(
        self, image_path: str,
        system_prompt: Optional[str] = None,
    ) -> Annotation:
        """Annotate a single photo using Qwen-VL.

        Args:
            image_path: Absolute path to the image file.
            system_prompt: Optional custom system prompt.
                           If None, loads from config or uses default.

        Returns:
            Structured Annotation.

        Raises:
            AnnotationError: If the API call fails or returns invalid JSON.
        """
        if system_prompt is None:
            try:
                from albumind.config import load_config
                cfg = load_config()
                system_prompt = (
                    cfg.indexing.prompt_template
                    or AnnotationPrompt.SYSTEM_PROMPT
                )
            except Exception:
                system_prompt = AnnotationPrompt.SYSTEM_PROMPT

        return retry_with_backoff(
            lambda: self._call_api(image_path, system_prompt),
            max_retries=3,
            base_delay=2.0,
        )

    def _call_api(
        self, image_path: str,
        system_prompt: str = "",
    ) -> Annotation:
        """Make the actual API call to DashScope."""
        try:
            image_data = _encode_image_base64(image_path)
            image_ext = image_path.rsplit(".", 1)[-1].lower()
            mime_type = {
                "jpg": "image/jpeg",
                "jpeg": "image/jpeg",
                "png": "image/png",
                "webp": "image/webp",
                "heic": "image/heic",
                "heif": "image/heic",
            }.get(image_ext, "image/jpeg")

            data_uri = f"data:{mime_type};base64,{image_data}"

            messages = [
                {
                    "role": "system",
                    "content": system_prompt,
                },
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {"url": data_uri},
                        },
                        {
                            "type": "text",
                            "text": AnnotationPrompt.USER_PROMPT,
                        },
                    ],
                },
            ]

            payload = {
                "model": self.model,
                "messages": messages,
                "max_tokens": 1024,
            }

            with httpx.Client(timeout=120.0) as client:
                response = client.post(
                    f"{self.base_url}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )

            if response.status_code == 401:
                raise AnnotationError(
                    "Authentication failed. Check OPENROUTER_API_KEY.",
                    provider=self.provider_name,
                    retryable=False,
                )

            if response.status_code == 429:
                raise AnnotationError(
                    f"Rate limited (429). Add credits at openrouter.ai. "
                    f"Response: {response.text[:200]}",
                    provider=self.provider_name,
                    retryable=True,
                )

            if response.status_code != 200:
                raise AnnotationError(
                    f"API error {response.status_code}: "
                    f"{response.text[:300]}",
                    provider=self.provider_name,
                    retryable=True,
                )

            result = response.json()
            content = result["choices"][0]["message"]["content"]
            return parse_annotation_response(
                content, provider=self.provider_name
            )

        except httpx.TimeoutException:
            raise AnnotationError(
                "Request timed out after 120 seconds",
                provider=self.provider_name,
                retryable=True,
            )
        except httpx.RequestError as e:
            raise AnnotationError(
                f"Network error: {e}",
                provider=self.provider_name,
                retryable=True,
            )
        except (KeyError, IndexError) as e:
            raise AnnotationError(
                f"Unexpected API response format: {e}",
                provider=self.provider_name,
                retryable=False,
            )
