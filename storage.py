import os
import aiofiles
from pathlib import Path

try:
    from google.cloud import storage as gcs
    GCS_AVAILABLE = True
except ImportError:
    GCS_AVAILABLE = False

GCS_BUCKET = os.getenv("GCS_BUCKET")
LOCAL_STORAGE_PATH = Path(os.getenv("LOCAL_STORAGE_PATH", "./uploads"))
BASE_URL = os.getenv("BASE_URL", "http://localhost:8080")


async def save_image(image_bytes: bytes, filename: str, content_type: str = "image/png") -> str:
    """Save an image to GCS or local disk and return its public URL."""
    if GCS_BUCKET and GCS_AVAILABLE:
        return _save_to_gcs(image_bytes, filename, content_type)
    return await _save_locally(image_bytes, filename)


def _save_to_gcs(image_bytes: bytes, filename: str, content_type: str) -> str:
    client = gcs.Client()
    bucket = client.bucket(GCS_BUCKET)
    blob = bucket.blob(f"textbook-images/{filename}")
    blob.upload_from_string(image_bytes, content_type=content_type)
    blob.make_public()
    return blob.public_url


async def _save_locally(image_bytes: bytes, filename: str) -> str:
    images_dir = LOCAL_STORAGE_PATH / "images"
    images_dir.mkdir(parents=True, exist_ok=True)
    file_path = images_dir / filename
    async with aiofiles.open(file_path, "wb") as f:
        await f.write(image_bytes)
    return f"{BASE_URL}/uploads/images/{filename}"
