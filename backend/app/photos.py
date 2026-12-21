from hashlib import sha256
from io import BytesIO
from threading import BoundedSemaphore

from fastapi import HTTPException, Request
from starlette.concurrency import run_in_threadpool
from PIL import Image, ImageOps

MAX_UPLOAD = 5_000_000
MAX_PIXELS = 24_000_000
MAX_EDGE = 1600
_slots = BoundedSemaphore(2)


def revision(photo_id: str | None):
    return sha256(f"evidence-revision:{photo_id}".encode()).hexdigest()[:32] if photo_id else None


def sanitize(raw: bytes) -> bytes:
    try:
        with _slots, Image.open(BytesIO(raw), formats=("JPEG", "PNG", "WEBP")) as image:
            if image.width * image.height > MAX_PIXELS or getattr(image, "is_animated", False):
                raise ValueError()
            image.load()
            image.thumbnail((MAX_EDGE, MAX_EDGE))
            pixels = ImageOps.exif_transpose(image).convert("RGB")
            pixels.info.clear()
            output = BytesIO()
            pixels.save(output, format="JPEG", quality=85)
            return output.getvalue()
    except (ValueError, OSError, SyntaxError, Image.DecompressionBombError, OverflowError):
        raise HTTPException(422, "invalid_photo") from None


async def read_image(request: Request) -> bytes:
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > MAX_UPLOAD:
            raise HTTPException(413, "invalid_photo")
        raw.extend(chunk)
    return await run_in_threadpool(sanitize, bytes(raw))
