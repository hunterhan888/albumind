"""Local LLM provider using Ollama API.

Uses Ollama's OpenAI-compatible API endpoint.
Default model: qwen2-vl:7b (or any Ollama multimodal model).

To use:
1. Install Ollama: https://ollama.com
2. Pull a model: `ollama pull qwen2-vl:7b`
3. Set as default provider: `--provider local`
"""

import logging
import os
from typing import Optional

import httpx

from albumind.annotator import (
    Annotation,
    AnnotationError,
    AnnotationPrompt,
    _encode_image_base64,
    parse_annotation_response,
    retry_with_backoff,
)

logger = logging.getLogger(__name__)

DEFAULT_BASE_URL = "http://localhost:11434/v1"
DEFAULT_MODEL = "qwen2-vl:7b"


class LocalProvider:
    """Local LLM provider via Ollama API.

    Uses Ollama's OpenAI-compatible chat completions endpoint.
    No API key required.
    """

    provider_name = "local"

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: str = DEFAULT_MODEL,
        base_url: str = DEFAULT_BASE_URL,
    ):
        self.api_key = api_key or ""
        self.model = model
        self.base_url = base_url.rstrip("/")

    def annotate(self, image_path: str) -> Annotation:
        """Annotate a single photo using local Ollama model."""
        return retry_with_backoff(
            lambda: self._call_api(image_path),
            max_retries=2,
            base_delay=2.0,
        )

    def _call_api(self, image_path: str) -> Annotation:
        """Make the actual API call to Ollama."""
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
                    "content": AnnotationPrompt.SYSTEM_PROMPT,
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

            with httpx.Client(timeout=300.0) as client:
                response = client.post(
                    f"{self.base_url}/chat/completions",
                    headers={
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )

            if response.status_code != 200:
                raise AnnotationError(
                    f"Ollama error {response.status_code}: "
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
                "Request timed out after 300 seconds",
                provider=self.provider_name,
                retryable=True,
            )
        except httpx.RequestError as e:
            raise AnnotationError(
                f"Connection error: {e}. Is Ollama running? "
                f"Check: curl {DEFAULT_BASE_URL}/models",
                provider=self.provider_name,
                retryable=True,
            )
        except (KeyError, IndexError) as e:
            raise AnnotationError(
                f"Unexpected API response format: {e}",
                provider=self.provider_name,
                retryable=False,
            )
