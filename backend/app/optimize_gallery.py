"""Preview, optimize, or verify stored ordinary and compensation gallery photos."""
import argparse
from collections import Counter
from contextlib import contextmanager, nullcontext
from hashlib import sha256
from io import BytesIO
import json
import os
import stat
from uuid import uuid4

from fastapi import HTTPException
from PIL import Image
from sqlalchemy import select

from .clock import utc_now
from .db import database_engine
from .photos import THUMBNAIL_EDGE, sanitize, thumbnail
from .scoring import expires
from .tables import compensation_missions, evidence, missions, rooms


@contextmanager
def private_backup_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise ValueError("Backup directory must be owned by the current user and have mode 0700.")
        yield fd
    finally:
        os.close(fd)


def backup_original(directory, table, photo_id, data):
    name = f"{table}-{photo_id}-{sha256(data).hexdigest()}.jpg"
    try:
        fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=directory)
    except FileExistsError:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        with os.fdopen(fd, "rb") as backup:
            info = os.fstat(backup.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or
                    stat.S_IMODE(info.st_mode) != 0o600 or backup.read() != data):
                raise ValueError("An existing backup could not be verified. No batch was written.")
            os.fsync(backup.fileno())
    else:
        with os.fdopen(fd, "wb") as backup:
            backup.write(data)
            backup.flush()
            os.fsync(backup.fileno())
    os.fsync(directory)


def valid_thumbnail(data):
    try:
        with Image.open(BytesIO(data), formats=("JPEG",)) as photo:
            if max(photo.size) > THUMBNAIL_EDGE:
                return False
            photo.verify()
            return True
    except (OSError, ValueError, Image.DecompressionBombError):
        return False


def optimize(pool, mode, room_code=None, batch_size=10, backup_dir=None):
    if mode == "apply" and backup_dir is None:
        raise ValueError("Apply requires a private backup directory on encrypted storage.")
    if not 1 <= batch_size <= 25:
        raise ValueError("Batch size must be between 1 and 25.")
    now = utc_now()
    query = select(rooms)
    if room_code:
        query = query.where(rooms.c.code == room_code)
    with pool.connect() as db:
        selected = db.execute(query).all()
    if room_code and not selected:
        raise ValueError("Room code did not match a room.")
    eligible = [room.id for room in selected if now < expires(room)]
    counts = Counter({key: 0 for key in (
        "photos", "original_bytes", "optimized_bytes", "potential_savings_bytes", "thumbnail_bytes",
        "already_processed", "needs_thumbnail", "no_compression_benefit", "invalid", "updated", "conflicts")})

    sources = ((evidence, evidence.c.mission_id, evidence.join(missions), missions.c.room_id),
               (compensation_missions, compensation_missions.c.id, compensation_missions, compensation_missions.c.room_id))
    for table, key, source, room_id in sources:
        last = ""
        while True:
            with pool.connect() as db:
                rows = db.execute(select(key.label("id"), table.c.jpeg, table.c.thumbnail, table.c.image_version)
                    .select_from(source).where(room_id.in_(eligible), key > last, table.c.jpeg.is_not(None))
                    .order_by(key).limit(batch_size)).all()
            if not rows:
                break
            last = rows[-1].id
            updates = []
            for row in rows:
                counts["photos"] += 1
                counts["original_bytes"] += len(row.jpeg)
                counts["optimized_bytes"] += len(row.jpeg)
                if row.thumbnail:
                    counts["thumbnail_bytes"] += len(row.thumbnail)
                    if mode == "verify" and not valid_thumbnail(row.thumbnail):
                        counts["invalid"] += 1
                    else:
                        counts["already_processed"] += 1
                    continue
                counts["needs_thumbnail"] += 1
                if mode == "verify":
                    continue
                try:
                    candidate = sanitize(row.jpeg)
                    jpeg = candidate if len(candidate) < len(row.jpeg) else row.jpeg
                    thumb = thumbnail(jpeg)
                except HTTPException:
                    counts["invalid"] += 1
                    continue
                saved = len(row.jpeg) - len(jpeg)
                counts["no_compression_benefit"] += not bool(saved)
                counts["optimized_bytes"] -= saved
                counts["potential_savings_bytes"] += saved
                counts["thumbnail_bytes"] += len(thumb)
                if mode == "apply":
                    if saved:
                        backup_original(backup_dir, table.name, row.id, row.jpeg)
                    updates.append((row, jpeg, thumb))

            # Encode and durably back up outside any transaction. Match the source bytes/version
            # so an upload, deletion or concurrent optimizer never has its work undone.
            if updates:
                with pool.begin() as db:
                    for row, jpeg, thumb in updates:
                        result = db.execute(table.update().where(key == row.id, table.c.jpeg == row.jpeg,
                            table.c.image_version.is_not_distinct_from(row.image_version), table.c.thumbnail.is_(None))
                            .values(jpeg=jpeg, thumbnail=thumb, image_version=uuid4().hex))
                        counts["updated" if result.rowcount else "conflicts"] += 1
    return dict(mode=mode, room=room_code, **counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", nargs="?", default="preview", choices=("preview", "apply", "verify"))
    parser.add_argument("--room-code", type=str.upper)
    parser.add_argument("--batch-size", type=int, default=10)
    parser.add_argument("--backup-dir", help="Existing mode-0700 directory on encrypted storage")
    args = parser.parse_args()
    if not os.getenv("DATABASE_URL", "").strip():
        parser.error("Export the intended PostgreSQL DATABASE_URL explicitly.")
    if args.mode == "apply" and not args.backup_dir:
        parser.error("Apply requires --backup-dir on encrypted storage.")
    pool = database_engine()
    if pool.dialect.name != "postgresql":
        parser.error("This maintenance command requires PostgreSQL.")
    context = private_backup_directory(args.backup_dir) if args.mode == "apply" else nullcontext()
    try:
        with context as backup_dir:
            result = optimize(pool, args.mode, args.room_code, args.batch_size, backup_dir)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
    print(json.dumps(result, indent=2))
    if result["invalid"] or (args.mode == "verify" and result["needs_thumbnail"]) or result["conflicts"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
