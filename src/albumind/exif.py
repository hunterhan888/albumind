"""EXIF metadata extraction from image files.

Extracts capture time, GPS coordinates, and camera model using
Pillow + piexif. For photos without EXIF data, GPS fields are
set to None (no LLM fallback) per spec refinement.
"""

from datetime import datetime
from typing import Optional

import piexif
from PIL import Image


class ExifData:
    """Extracted EXIF metadata from a photo."""

    def __init__(
        self,
        taken_at: Optional[str] = None,
        gps_lat: Optional[float] = None,
        gps_lng: Optional[float] = None,
        camera_model: Optional[str] = None,
    ):
        self.taken_at = taken_at
        self.gps_lat = gps_lat
        self.gps_lng = gps_lng
        self.camera_model = camera_model


def _gps_to_decimal(
    coordinates: tuple, reference: bytes
) -> float:
    """Convert EXIF GPS coordinates to decimal degrees."""
    degrees = (
        float(coordinates[0][0]) / float(coordinates[0][1])
        if isinstance(coordinates[0], tuple)
        else float(coordinates[0])
    )
    minutes = (
        float(coordinates[1][0]) / float(coordinates[1][1])
        if isinstance(coordinates[1], tuple)
        else float(coordinates[1])
    )
    seconds = (
        float(coordinates[2][0]) / float(coordinates[2][1])
        if isinstance(coordinates[2], tuple)
        else float(coordinates[2])
    )

    decimal = degrees + minutes / 60.0 + seconds / 3600.0

    # Apply reference direction (N/S/E/W)
    if reference in (b"S", b"W"):
        decimal = -decimal

    return round(decimal, 6)


def extract_exif(file_path: str) -> ExifData:
    """Extract EXIF metadata from an image file.

    Args:
        file_path: Absolute path to the image file.

    Returns:
        ExifData with extracted metadata. Fields will be None
        if not available in the EXIF data.
    """
    try:
        exif_dict = piexif.load(file_path)
    except Exception:
        # No EXIF data available (e.g., screenshot, web image)
        return ExifData()

    exif_ifd = exif_dict.get("Exif", {})
    gps_ifd = exif_dict.get("GPS", {})

    # Extract capture time
    taken_at: Optional[str] = None
    date_str = exif_ifd.get(piexif.ExifIFD.DateTimeOriginal)
    if date_str:
        try:
            dt = datetime.strptime(
                date_str.decode("utf-8"), "%Y:%m:%d %H:%M:%S"
            )
            taken_at = dt.isoformat()
        except (ValueError, AttributeError):
            pass

    # Extract GPS coordinates
    gps_lat: Optional[float] = None
    gps_lng: Optional[float] = None

    try:
        lat_data = gps_ifd.get(piexif.GPSIFD.GPSLatitude)
        lat_ref = gps_ifd.get(piexif.GPSIFD.GPSLatitudeRef, b"N")
        if lat_data:
            gps_lat = _gps_to_decimal(lat_data, lat_ref)

        lng_data = gps_ifd.get(piexif.GPSIFD.GPSLongitude)
        lng_ref = gps_ifd.get(piexif.GPSIFD.GPSLongitudeRef, b"E")
        if lng_data:
            gps_lng = _gps_to_decimal(lng_data, lng_ref)
    except Exception:
        pass

    # Extract camera model
    camera_model: Optional[str] = None
    ifd = exif_dict.get("0th", {})
    model = ifd.get(piexif.ImageIFD.Model)
    if model:
        try:
            camera_model = model.decode("utf-8").strip()
        except (AttributeError, UnicodeDecodeError):
            camera_model = str(model).strip()

    return ExifData(
        taken_at=taken_at,
        gps_lat=gps_lat,
        gps_lng=gps_lng,
        camera_model=camera_model,
    )
