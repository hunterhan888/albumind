"""Directory scanner for discovering and validating image files.

Discovers supported image files (JPEG, PNG, WebP, HEIC) recursively,
computes SHA-256 hashes, and verifies file integrity.
"""

import hashlib
import os
from pathlib import Path
from typing import Iterator, Optional

from PIL import Image

from albumind.models import Photo

# Supported image formats (lowercase extensions)
SUPPORTED_FORMATS: set[str] = {
    ".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif"
}


def _compute_hash(file_path: str) -> str:
    """Compute SHA-256 hash of file contents."""
    sha256 = hashlib.sha256()
    with open(file_path, "rb") as f:
        # Read in chunks to handle large files
        for chunk in iter(lambda: f.read(65536), b""):
            sha256.update(chunk)
    return sha256.hexdigest()


def _detect_format(file_path: str) -> Optional[str]:
    """Detect image format from file extension."""
    ext = Path(file_path).suffix.lower()
    format_map = {
        ".jpg": "JPEG",
        ".jpeg": "JPEG",
        ".png": "PNG",
        ".webp": "WebP",
        ".heic": "HEIC",
        ".heif": "HEIC",
    }
    return format_map.get(ext.upper()) or format_map.get(ext)


def _verify_integrity(file_path: str) -> bool:
    """Verify image file integrity using Pillow.

    Returns True if the file is a valid image, False otherwise.
    Uses Image.verify() which checks the file header without
    loading the full image into memory.
    """
    try:
        with Image.open(file_path) as img:
            img.verify()
        return True
    except Exception:
        return False


def incremental_scan(
    directory: str,
    storage: "Storage",
    recursive: bool = True,
) -> tuple[list[Photo], list[Photo], list[Photo]]:
    """Compare filesystem scan results against database.

    Returns three lists:
        new_photos: Files not in database → need annotation
        changed_photos: Files with different hash → re-annotate
        stale_photos: Database entries with no matching file → mark
    """
    from albumind.storage import Storage
    fs_photos = list(scan_directory(directory, recursive))

    new_photos: list[Photo] = []
    changed_photos: list[Photo] = []
    stale_photos: list[Photo] = []

    # Build lookup of filesystem photos by hash
    fs_by_hash = {p.file_hash: p for p in fs_photos}

    # Get all database entries for this directory
    if not isinstance(storage, Storage):
        raise TypeError("storage must be a Storage instance")

    # For simplicity, get all photos (resume across sessions)
    try:
        db_photos = storage.get_all_photos()
    except RuntimeError:
        # Database may not have the table yet — new session
        db_photos = []

    db_by_hash = {p.file_hash: p for p in db_photos}

    # Classify photos
    for photo in fs_photos:
        if photo.file_hash not in db_by_hash:
            new_photos.append(photo)
        elif db_by_hash[photo.file_hash].file_path != photo.file_path:
            # Same hash, different path → file was moved; update path
            photo.id = db_by_hash[photo.file_hash].id
            changed_photos.append(photo)

    # Find stale entries (in DB but missing from filesystem)
    for db_hash, db_photo in db_by_hash.items():
        if db_hash not in fs_by_hash:
            stale_photos.append(db_photo)

    return new_photos, changed_photos, stale_photos


def scan_directory(
    directory: str,
    recursive: bool = True,
) -> Iterator[Photo]:
    """Scan a directory for supported image files.

    Args:
        directory: Path to the directory to scan.
        recursive: Whether to scan subdirectories recursively.

    Yields:
        Photo objects for each discovered image file.
        Corrupted files are logged but not yielded.
    """
    scan_path = Path(directory)
    if not scan_path.exists():
        raise FileNotFoundError(f"Directory not found: {directory}")
    if not scan_path.is_dir():
        raise NotADirectoryError(
            f"Path is not a directory: {directory}"
        )

    glob_pattern = "**/*" if recursive else "*"

    for entry in scan_path.glob(glob_pattern):
        if not entry.is_file():
            continue

        ext = entry.suffix.lower()
        if ext not in SUPPORTED_FORMATS:
            continue

        file_path = str(entry.resolve())

        # Verify file integrity [FR-011]
        if not _verify_integrity(file_path):
            import logging
            logging.warning(
                "Corrupted file detected, skipping: %s", file_path
            )
            continue

        file_size = entry.stat().st_size
        file_hash = _compute_hash(file_path)
        file_format = _detect_format(file_path)

        yield Photo(
            file_path=file_path,
            file_hash=file_hash,
            file_size=file_size,
            file_format=file_format,
            processing_state="pending",
        )
