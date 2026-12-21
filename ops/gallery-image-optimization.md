# Gallery image optimization

Migration `0012_gallery_thumbnails` adds nullable thumbnail and image-version columns to the ordinary evidence and compensation mission tables. The migration does not rewrite JPEGs. Apply it before starting the updated backend.

```sh
# Local, from the repository root
(cd backend && .venv/bin/alembic upgrade 0012_gallery_thumbnails)

# Production, with the intended production DATABASE_URL exported securely
(cd backend && python -m alembic upgrade 0012_gallery_thumbnails)
```

The optional maintenance pass covers retained ordinary and compensation photos. Meeting photos use a generated preview and stay outside the backfill. The tool changes only image bytes, thumbnails and cache versions. It keeps gallery photo IDs and their associated reactions and comments. It uses small batches, prepares and backs up bytes before opening a write transaction, and skips rows changed or removed by gameplay during processing.

Run the following commands from `backend/` with the intended PostgreSQL `DATABASE_URL` securely exported. Preview is the default. In production use the project Python environment, such as `python` in Render's shell in place of `.venv/bin/python`. Use `--room-code` to limit the operation to a room. Omit it only when intentionally working across all unexpired rooms.

```sh
# Read-only estimate for room 8XE4T7
.venv/bin/python -m app.optimize_gallery --room-code 8XE4T7 --batch-size 10

# Run only after reviewing the estimate. Choose an encrypted volume outside the checkout.
mkdir -m 700 /path/on/encrypted-volume/secret-friend-gallery-backup
.venv/bin/python -m app.optimize_gallery apply --room-code 8XE4T7 --batch-size 10 \
  --backup-dir /path/on/encrypted-volume/secret-friend-gallery-backup

# Read-only check
.venv/bin/python -m app.optimize_gallery verify --room-code 8XE4T7 --batch-size 10
```

Preview reports original and projected full-image bytes, potential savings, and separate thumbnail bytes. Full images are replaced only when the result is smaller. Apply writes and syncs an exact copy of each original to an owner-only backup file before any replacement. Keep backup copies private and dispose of them under the applicable photo retention policy. Verify expects zero missing or invalid thumbnails. If apply reports conflicts, preview again. A rerun skips already processed rows.
