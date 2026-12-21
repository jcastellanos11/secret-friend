from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from threading import BoundedSemaphore

from fastapi import HTTPException, Request
from starlette.concurrency import run_in_threadpool
from PIL import Image, ImageOps

MAX_UPLOAD = 5_000_000
MAX_PIXELS = 24_000_000
MAX_EDGE = 1200
JPEG_QUALITY = 75
THUMBNAIL_EDGE = 400
THUMBNAIL_QUALITY = 70
_slots = BoundedSemaphore(2)


@dataclass(frozen=True)
class EvidenceImages:
    jpeg: bytes
    thumbnail: bytes


def revision(photo_id: str | None):
    return sha256(f"evidence-revision:{photo_id}".encode()).hexdigest()[:32] if photo_id else None


def encode(pixels, quality):
    output = BytesIO()
    pixels.save(output, format="JPEG", quality=quality, optimize=True)
    return output.getvalue()


def compress(raw: bytes, edge: int, quality: int, *, include_thumbnail=False):
    try:
        with _slots, Image.open(BytesIO(raw), formats=("JPEG", "PNG", "WEBP")) as image:
            if image.width * image.height > MAX_PIXELS or getattr(image, "is_animated", False):
                raise ValueError()
            ImageOps.exif_transpose(image, in_place=True)
            image.thumbnail((edge, edge))
            pixels = image.convert("RGB")
            pixels.info.clear()
            jpeg = encode(pixels, quality)
            if include_thumbnail:
                pixels.thumbnail((THUMBNAIL_EDGE, THUMBNAIL_EDGE))
                return EvidenceImages(jpeg, encode(pixels, THUMBNAIL_QUALITY))
            return jpeg
    except (ValueError, OSError, SyntaxError, Image.DecompressionBombError, OverflowError):
        raise HTTPException(422, "invalid_photo") from None


def sanitize(raw: bytes) -> bytes:
    return compress(raw, MAX_EDGE, JPEG_QUALITY)


def thumbnail(raw: bytes) -> bytes:
    return compress(raw, THUMBNAIL_EDGE, THUMBNAIL_QUALITY)


def evidence_images(raw: bytes) -> EvidenceImages:
    return compress(raw, MAX_EDGE, JPEG_QUALITY, include_thumbnail=True)


async def read_image(request: Request, process=sanitize):
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > MAX_UPLOAD:
            raise HTTPException(413, "invalid_photo")
        raw.extend(chunk)
    return await run_in_threadpool(process, bytes(raw))


async def read_evidence(request: Request) -> EvidenceImages:
    return await read_image(request, evidence_images)
