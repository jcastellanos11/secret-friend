import sqlalchemy as sa

from .db import metadata

accounts = sa.Table(
    "accounts", metadata,
    sa.Column("id", sa.String(32), primary_key=True),
    sa.Column("username", sa.String(48), nullable=False),
    sa.Column("name_key", sa.Text, nullable=False, unique=True),
    sa.Column("password_hash", sa.Text),
    sa.Column("session_hash", sa.String(64), unique=True),
    sa.Column("recovery_hash", sa.String(64), unique=True),
)

rooms = sa.Table(
    "rooms", metadata,
    sa.Column("id", sa.String(32), primary_key=True),
    sa.Column("code", sa.String(6), nullable=False),
    sa.Column("invite", sa.String(43), unique=True, nullable=False),
    sa.Column("days", sa.Integer, nullable=False),
    sa.Column("capacity", sa.Integer, nullable=False),
    sa.Column("timezone", sa.String(100), nullable=False),
    sa.Column("start_date", sa.Date, nullable=False),
    sa.Column("teasing", sa.Boolean, nullable=False, server_default=sa.false()),
    sa.Column("vote_time", sa.Time, nullable=False),
    sa.Column("vote_close_time", sa.Time),
    sa.Column("reveal_time", sa.Time, nullable=False),
    sa.Column("minimum", sa.Numeric(12, 2)),
    sa.Column("maximum", sa.Numeric(12, 2)),
    sa.Column("currency", sa.String(3)),
    sa.Column("drawn_at", sa.DateTime(timezone=True)),
    sa.CheckConstraint("days BETWEEN 5 AND 14 AND capacity BETWEEN 4 AND 20"),
    sa.CheckConstraint("vote_time < reveal_time"),
    sa.CheckConstraint(
        "(minimum IS NULL AND maximum IS NULL AND currency IS NULL) OR "
        "(minimum IS NOT NULL AND maximum IS NOT NULL AND currency IS NOT NULL "
        "AND minimum >= 0 AND maximum >= minimum AND maximum > 0)"
    ),
)

players = sa.Table(
    "players", metadata,
    sa.Column("id", sa.String(32), primary_key=True),
    sa.Column("room_id", sa.ForeignKey("rooms.id"), nullable=False),
    sa.Column("account_id", sa.ForeignKey("accounts.id"), nullable=False),
    sa.Column("nickname", sa.String(32), nullable=False),
    sa.Column("name_key", sa.Text, nullable=False),
    sa.Column("avatar", sa.String(12), nullable=False),
    sa.Column("wishlist", sa.String(500), nullable=False),
    sa.Column("expelled_at", sa.DateTime(timezone=True)),
    sa.Column("role", sa.String(12), nullable=False),
    sa.Column("session_hash", sa.String(64), unique=True, nullable=False),
    sa.Column("recovery_hash", sa.String(64), unique=True, nullable=False),
    sa.Column("password_hash", sa.Text),
    sa.Column("reset_expires_at", sa.DateTime(timezone=True)),
    sa.UniqueConstraint("room_id", "id"),
    sa.UniqueConstraint("room_id", "name_key"),
    sa.CheckConstraint("role IN ('host','player','nominee','moderator')"),
)
sa.Index("room_code", rooms.c.code, unique=True)
sa.Index("one_membership", players.c.account_id, players.c.room_id, unique=True)

for name, condition in [
    ("single_host", "role = 'host'"),
    ("single_secondary", "role IN ('nominee','moderator')"),
]:
    sa.Index(name, players.c.room_id, unique=True,
             postgresql_where=sa.text(condition), sqlite_where=sa.text(condition))

assignments = sa.Table(
    "assignments", metadata,
    sa.Column("room_id", sa.String(32), primary_key=True),
    sa.Column("giver", sa.String(32), primary_key=True),
    sa.Column("suspended", sa.Boolean, nullable=False, server_default=sa.false()),
    sa.Column("recipient", sa.String(32), nullable=False),
    sa.UniqueConstraint("room_id", "recipient"),
    sa.CheckConstraint("giver <> recipient"),
    sa.ForeignKeyConstraint(["room_id", "giver"], ["players.room_id", "players.id"]),
    sa.ForeignKeyConstraint(["room_id", "recipient"], ["players.room_id", "players.id"]),
)

notes = sa.Table(
    "notes", metadata,
    sa.Column("room_id", sa.String(32), primary_key=True),
    sa.Column("giver", sa.String(32), primary_key=True),
    sa.Column("day", sa.Integer, primary_key=True),
    sa.Column("body", sa.String(500), nullable=False),
    sa.Column("sweet", sa.String(16)),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(["room_id", "giver"], ["assignments.room_id", "assignments.giver"]),
    sa.CheckConstraint("day BETWEEN 1 AND 14"),
)

missions = sa.Table(
    "missions", metadata,
    sa.Column("id", sa.String(32), primary_key=True),
    sa.Column("room_id", sa.String(32), nullable=False),
    sa.Column("giver", sa.String(32), nullable=False),
    sa.Column("day", sa.Integer, nullable=False),
    sa.Column("attempt", sa.Integer, nullable=False),
    sa.Column("catalog_id", sa.String(64)),
    sa.Column("prompt", sa.JSON, nullable=False),
    sa.Column("status", sa.String(16), nullable=False),
    sa.Column("rating", sa.Integer),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("was_accepted", sa.Boolean, nullable=False, server_default=sa.false()),
    sa.Column("submitted_at", sa.DateTime(timezone=True)),
    sa.Column("rated_at", sa.DateTime(timezone=True)),
    sa.Column("resolved_at", sa.DateTime(timezone=True)),
    sa.ForeignKeyConstraint(["room_id", "giver"], ["assignments.room_id", "assignments.giver"]),
    sa.UniqueConstraint("room_id", "giver", "day", "attempt"),
    sa.CheckConstraint("day BETWEEN 1 AND 14 AND attempt BETWEEN 1 AND 8"),
    sa.CheckConstraint("status IN ('offered','accepted','submitted','rated','auto_rated',"
                       "'rejected','protected','expired')"),
    sa.CheckConstraint("rating BETWEEN 1 AND 5"),
    sa.CheckConstraint("(rating IS NOT NULL) = (status IN ('rated','auto_rated'))"),
)
pending = sa.text("status IN ('offered','accepted','submitted')")
sa.Index("pending_missions_by_giver", missions.c.room_id, missions.c.giver,
         postgresql_where=pending, sqlite_where=pending)

evidence = sa.Table(
    "evidence", metadata,
    sa.Column("mission_id", sa.String(32), sa.ForeignKey("missions.id"), primary_key=True),
    sa.Column("photo_id", sa.String(32)),
    sa.Column("jpeg", sa.LargeBinary, nullable=False),
    sa.Column("thumbnail", sa.LargeBinary),
    sa.Column("image_version", sa.String(32)),
)

score_events = sa.Table(
    "score_events", metadata,
    sa.Column("room_id", sa.String(32), primary_key=True),
    sa.Column("player_id", sa.String(32), primary_key=True),
    sa.Column("day", sa.Integer, primary_key=True),
    sa.Column("event", sa.String(64), primary_key=True),
    sa.Column("amount", sa.Integer, nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(["room_id", "player_id"], ["players.room_id", "players.id"]),
)

settlements = sa.Table(
    "settlements", metadata,
    sa.Column("room_id", sa.String(32), sa.ForeignKey("rooms.id"), primary_key=True),
    sa.Column("day", sa.Integer, primary_key=True),
    sa.Column("settled_at", sa.DateTime(timezone=True), nullable=False),
)

sa.Index("unique_photo", evidence.c.photo_id, unique=True)

final_notes = sa.Table(
    "final_notes", metadata,
    sa.Column("id", sa.String(32), primary_key=True),
    sa.Column("room_id", sa.String(32), nullable=False),
    sa.Column("sender", sa.String(32), nullable=False),
    sa.Column("recipient", sa.String(32), nullable=False),
    sa.Column("slot", sa.Integer, nullable=False),
    sa.Column("body", sa.String(500), nullable=False),
    sa.Column("sweet", sa.String(16)),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(["room_id", "sender"], ["players.room_id", "players.id"]),
    sa.ForeignKeyConstraint(["room_id", "recipient"], ["players.room_id", "players.id"]),
    sa.UniqueConstraint("room_id", "sender", "slot"),
    sa.CheckConstraint("slot BETWEEN 1 AND 50 AND sender <> recipient"),
    sa.Index("final_notes_inbox", "room_id", "recipient", "created_at", "id"),
)

reports = sa.Table(
    "reports", metadata,
    sa.Column("id", sa.String(32), primary_key=True),
    sa.Column("room_id", sa.String(32), nullable=False),
    sa.Column("reporter", sa.String(32), nullable=False),
    sa.Column("subject", sa.String(32), nullable=False),
    sa.Column("kind", sa.String(12), nullable=False),
    sa.Column("ref", sa.String(32), nullable=False),
    sa.Column("reason", sa.String(24), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("reviewer", sa.String(32)),
    sa.Column("action", sa.String(12)),
    sa.Column("resolved_at", sa.DateTime(timezone=True)),
    sa.ForeignKeyConstraint(["room_id", "reporter"], ["players.room_id", "players.id"]),
    sa.ForeignKeyConstraint(["room_id", "subject"], ["players.room_id", "players.id"]),
    sa.ForeignKeyConstraint(["room_id", "reviewer"], ["players.room_id", "players.id"]),
    sa.UniqueConstraint("room_id", "reporter", "kind", "ref"),
    sa.CheckConstraint("reporter <> subject AND reviewer <> subject AND reviewer <> reporter"),
    sa.CheckConstraint("kind IN ('photo','mission','note','comment','final_note')", name="reports_kind_check"),
    sa.CheckConstraint("action IN ('dismiss','remove','warn','expel')"),
)

votes = sa.Table(
    "votes", metadata,
    sa.Column("room_id", sa.String(32), primary_key=True),
    sa.Column("voter", sa.String(32), primary_key=True),
    sa.Column("guess", sa.String(32)),
    sa.Column("favorite", sa.String(32)),
    sa.ForeignKeyConstraint(["room_id", "voter"], ["players.room_id", "players.id"]),
    sa.ForeignKeyConstraint(["room_id", "guess"], ["players.room_id", "players.id"]),
    sa.ForeignKeyConstraint(["room_id", "favorite"], ["players.room_id", "players.id"]),
    sa.CheckConstraint("guess <> voter AND favorite <> voter"),
)

finals = sa.Table(
    "finals", metadata,
    sa.Column("room_id", sa.ForeignKey("rooms.id"), primary_key=True),
    sa.Column("standings", sa.JSON, nullable=False),
    sa.Column("settled_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("published_at", sa.DateTime(timezone=True)),
)

meeting_photos = sa.Table(
    "meeting_photos", metadata,
    sa.Column("id", sa.String(32), primary_key=True),
    sa.Column("room_id", sa.String(32), nullable=False),
    sa.Column("uploader", sa.String(32), nullable=False),
    sa.Column("jpeg", sa.LargeBinary, nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(["room_id", "uploader"], ["players.room_id", "players.id"]),
)


notifications = sa.Table(
    "notifications", metadata,
    sa.Column("id", sa.String(32), primary_key=True),
    sa.Column("room_id", sa.String(32), nullable=False),
    sa.Column("player_id", sa.String(32), nullable=False),
    sa.Column("kind", sa.String(24), nullable=False),
    sa.Column("event_key", sa.String(32), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("read_at", sa.DateTime(timezone=True)),
    sa.ForeignKeyConstraint(["room_id", "player_id"], ["players.room_id", "players.id"]),
    sa.UniqueConstraint("room_id", "player_id", "kind", "event_key", name="notification_event"),
)
sa.Index("notification_inbox", notifications.c.player_id, notifications.c.created_at)


second_reviews = sa.Table(
    "second_reviews", metadata,
    sa.Column("id", sa.String(32), primary_key=True),
    sa.Column("room_id", sa.String(32), nullable=False),
    sa.Column("mission_id", sa.ForeignKey("missions.id"), nullable=False, unique=True),
    sa.Column("reviewer", sa.String(32), nullable=False),
    sa.Column("deadline", sa.DateTime(timezone=True), nullable=False),
    sa.Column("status", sa.String(12), nullable=False),
    sa.Column("rating", sa.Integer),
    sa.ForeignKeyConstraint(["room_id", "reviewer"], ["players.room_id", "players.id"]),
    sa.CheckConstraint("status IN ('pending', 'completed', 'expired')"),
    sa.CheckConstraint("rating BETWEEN 1 AND 5"),
    sa.CheckConstraint("(rating IS NOT NULL) = (status = 'completed')"),
)
sa.Index("second_reviews_room_status", second_reviews.c.room_id, second_reviews.c.status)


compensation_config = sa.Table(
    "compensation_config", metadata,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("activated_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("id = 1"),
)


compensation_batches = sa.Table(
    "compensation_batches", metadata,
    sa.Column("room_id", sa.String(32), sa.ForeignKey("rooms.id"), primary_key=True),
    sa.Column("source_day", sa.Integer, primary_key=True),
)


compensation_missions = sa.Table(
    "compensation_missions", metadata,
    sa.Column("id", sa.String(32), primary_key=True),
    sa.Column("room_id", sa.String(32), nullable=False),
    sa.Column("source_day", sa.Integer, nullable=False),
    sa.Column("player_id", sa.String(32), nullable=False),
    sa.Column("slot", sa.Integer, nullable=False),
    sa.Column("day", sa.Integer, nullable=False),
    sa.Column("prompt", sa.JSON, nullable=False),
    sa.Column("status", sa.String(12), nullable=False),
    sa.Column("jpeg", sa.LargeBinary),
    sa.Column("thumbnail", sa.LargeBinary),
    sa.Column("image_version", sa.String(32)),
    sa.Column("review_id", sa.String(32), unique=True),
    sa.Column("reviewer", sa.String(32)),
    sa.Column("review_deadline", sa.DateTime(timezone=True)),
    sa.Column("rating", sa.Integer),
    sa.ForeignKeyConstraint(["room_id", "source_day"], ["compensation_batches.room_id", "compensation_batches.source_day"]),
    sa.ForeignKeyConstraint(["room_id", "player_id"], ["players.room_id", "players.id"]),
    sa.ForeignKeyConstraint(["room_id", "reviewer"], ["players.room_id", "players.id"]),
    sa.UniqueConstraint("room_id", "source_day", "player_id", "slot", name="compensation_slot"),
    sa.CheckConstraint("slot BETWEEN 1 AND 3 AND day BETWEEN 1 AND 14"),
    sa.CheckConstraint("status IN ('offered','submitted','rated','auto_rated','expired')"),
    sa.CheckConstraint("rating BETWEEN 1 AND 5"),
    sa.CheckConstraint("(rating IS NOT NULL) = (status IN ('rated','auto_rated'))"),
)

gallery_reactions = sa.Table(
    "gallery_reactions", metadata,
    sa.Column("room_id", sa.String(32), primary_key=True),
    sa.Column("photo_id", sa.String(32), primary_key=True),
    sa.Column("author_id", sa.String(32), primary_key=True),
    sa.Column("reaction", sa.String(10), nullable=False),
    sa.ForeignKeyConstraint(["room_id", "author_id"], ["players.room_id", "players.id"]),
    sa.CheckConstraint("reaction IN ('angry','sick','heart','laugh','confused')"),
)

gallery_comments = sa.Table(
    "gallery_comments", metadata,
    sa.Column("id", sa.String(32), primary_key=True),
    sa.Column("room_id", sa.String(32), nullable=False),
    sa.Column("photo_id", sa.String(32), nullable=False),
    sa.Column("author_id", sa.String(32), nullable=False),
    sa.Column("body", sa.Text, nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(["room_id", "author_id"], ["players.room_id", "players.id"]),
    sa.CheckConstraint("length(body) BETWEEN 1 AND 300"),
    sa.Index("gallery_comments_photo", "room_id", "photo_id", "created_at"),
)


bonus_missions = sa.Table(
    "bonus_missions", metadata,
    sa.Column("id", sa.String(32), primary_key=True),
    sa.Column("room_id", sa.String(32), nullable=False),
    sa.Column("player_id", sa.String(32), nullable=False),
    sa.Column("day", sa.Integer, nullable=False),
    sa.Column("prompt", sa.JSON, nullable=False),
    sa.Column("status", sa.String(12), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("submitted_at", sa.DateTime(timezone=True)),
    sa.Column("completion_deadline", sa.DateTime(timezone=True), nullable=False),
    sa.Column("jpeg", sa.LargeBinary),
    sa.Column("thumbnail", sa.LargeBinary),
    sa.Column("image_version", sa.String(32)),
    sa.Column("review_id", sa.String(32), unique=True),
    sa.Column("reviewer", sa.String(32), nullable=False),
    sa.Column("review_deadline", sa.DateTime(timezone=True)),
    sa.Column("rating", sa.Integer),
    sa.ForeignKeyConstraint(["room_id", "player_id"], ["players.room_id", "players.id"]),
    sa.ForeignKeyConstraint(["room_id", "reviewer"], ["players.room_id", "players.id"]),
    sa.CheckConstraint("day BETWEEN 1 AND 14"),
    sa.CheckConstraint("status IN ('offered','submitted','rated','auto_rated','expired')"),
    sa.CheckConstraint("rating BETWEEN 1 AND 5"),
    sa.CheckConstraint("(rating IS NOT NULL) = (status IN ('rated','auto_rated'))"),
    sa.Index("bonus_room_status", "room_id", "status"),
)
