"""Pydantic data models for the indexing pipeline.

Defines the core entities: Photo, Annotation, IndexingSession, ProcessingResult.
Maps to the data-model.md schema.
"""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator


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
        if len(v) < 6 or len(v) > 18:
            raise ValueError(
                f"tags must have 6-18 items, got {len(v)}"
            )
        return v


class Photo(BaseModel):
    """Source image file with metadata.

    The `id` and `created_at` are database-generated.
    This model is used for both input (scanner) and output (storage).
    """

    id: Optional[int] = None
    file_path: str
    file_hash: str
    file_size: Optional[int] = None
    file_format: Optional[str] = None
    taken_at: Optional[str] = None
    gps_lat: Optional[float] = None
    gps_lng: Optional[float] = None
    camera_model: Optional[str] = None
    processing_state: str = "pending"

    # Annotation fields (populated after LLM call)
    caption_short: Optional[str] = None
    caption_long: Optional[str] = None
    scene: Optional[str] = None
    tags: Optional[str] = None  # JSON array as TEXT
    main_subjects: Optional[str] = None
    activities: Optional[str] = None
    style_labels: Optional[str] = None
    quality_flags: Optional[str] = None
    people_count: Optional[int] = None
    embedding: Optional[bytes] = None
    llm_provider: Optional[str] = None
    annotation_version: Optional[int] = 1
    annotated_at: Optional[str] = None


class IndexingSession(BaseModel):
    """Tracks configuration and lifecycle of a single indexing run."""

    id: Optional[int] = None
    source_dir: str
    db_path: str
    llm_provider: Optional[str] = None
    llm_model: Optional[str] = None
    batch_size: int = 1
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    total_photos: int = 0
    processed: int = 0
    failed: int = 0
    skipped: int = 0


class ProcessingResult(BaseModel):
    """Summary of a completed or interrupted indexing run."""

    total: int = 0
    new: int = 0
    updated: int = 0
    skipped: int = 0
    failed: int = 0
    duration_seconds: float = 0.0
