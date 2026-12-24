from datetime import date, datetime, time
from decimal import Decimal
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, SecretStr, StringConstraints, model_validator

Nickname = Annotated[str, StringConstraints(strip_whitespace=True), Field(min_length=1, max_length=32, pattern=r"^[^\x00-\x1f]+$")]
Wish = Annotated[str, StringConstraints(strip_whitespace=True), Field(max_length=500, pattern=r"^[^\x00]*$")]
Money = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]
Secret = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{43}$")]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Settings(Input):
    teasing: bool = Field(False, strict=True)
    days: int = Field(ge=5, le=14, strict=True)
    capacity: int = Field(ge=4, le=20, strict=True)
    timezone: str = Field(max_length=100)
    start_date: date
    vote_time: time = time(18)
    vote_close_time: time | None = None
    reveal_time: time = time(20)
    minimum: Money | None = None
    maximum: Money | None = None
    currency: str | None = Field(None, pattern="^[A-Z]{3}$")

    @model_validator(mode="after")
    def validate_settings(self):
        try:
            ZoneInfo(self.timezone)
        except (ValueError, ZoneInfoNotFoundError, OSError):
            raise ValueError("timezone") from None
        if any(t.tzinfo or t.second or t.microsecond for t in (self.vote_time, self.vote_close_time, self.reveal_time) if t is not None):
            raise ValueError("local minutes required")
        if (self.vote_time >= self.reveal_time or self.vote_close_time is not None
                and not time.min < self.vote_close_time < self.reveal_time):
            raise ValueError("schedule")
        if any(x is not None for x in (self.minimum, self.maximum, self.currency)):
            if (self.currency is None or self.minimum is None or not self.maximum
                    or self.minimum > self.maximum):
                raise ValueError("budget")
        return self


class DisplayName(Input):
    nickname: Nickname


class Avatar(Input):
    avatar: Literal["🦊", "🐼", "🐸", "🐙", "🦉", "🐯", "🐳", "🐝",
                     "🐱", "🐶", "🐰", "🐨", "🦝", "🐧", "🦦", "🦄"]


class Profile(Avatar):
    nickname: Nickname
    wishlist: Wish = ""


class NewPassword(Input):
    password: SecretStr
    confirmation: SecretStr

    @model_validator(mode="after")
    def check_password(self):
        if not 8 <= len(self.password) <= 1024 or self.password != self.confirmation:
            raise ValueError("password")
        return self


class Create(Profile):
    settings: Settings


class Invitation(Input):
    invite: str = Field(pattern=r"^([A-Za-z0-9]{6}|[A-Za-z0-9_-]{43})$")


class Join(Profile, Invitation):
    pass


class Username(Input):
    username: Annotated[str, StringConstraints(strip_whitespace=True),
                        Field(min_length=1, max_length=48, pattern=r"^[^\x00-\x1f]+$")]


class Register(Username, NewPassword):
    pass


class Login(Username):
    password: SecretStr = Field(max_length=1024)


class Recover(Register):
    code: Secret


class Verify(Input):
    password: SecretStr = Field(max_length=1024)


class Preview(Settings):
    can_join: bool
    code: str


class Credentials(BaseModel):
    session: str
    recovery: str | None = None


class Membership(BaseModel):
    room_id: str
    code: str
    nickname: str
    start_date: date


class Account(BaseModel):
    username: str
    rooms: list[Membership]
    needs_password: bool


class RoomRef(BaseModel):
    room_id: str


class RecoveryCode(BaseModel):
    recovery: str


class PlayerTarget(Input):
    player_id: str = Field(pattern="^[a-f0-9]{32}$")


class Wishlist(Input):
    wishlist: Wish


class Member(BaseModel):
    id: str
    nickname: str
    avatar: str
    role: Literal["host", "player", "nominee", "moderator"]


Sweet = Literal[
    "donut", "chocolate", "cupcake", "cookie", "candy", "lollipop", "cake", "iceCream",
    "coffee", "beer", "wine", "bubbleTea", "tea", "soda", "juice", "milk",
    "pizza", "burger", "fries", "croissant", "taco", "popcorn", "strawberry", "orange",
    "cigarette", "sunflower", "teddy", "letter", "clover", "heart", "star", "gift",
    "middleFinger", "thumbsUp", "thumbsDown", "victoryHand", "loveYou", "rockOn",
    "okHand", "clapping", "heartHands", "pinchedFingers", "fistBump", "callMe",
    "raisedHands", "foldedHands", "fingerHeart",
]
MissionId = Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]
Prompt = dict[str, str]


class DayInput(Input):
    day: int = Field(strict=True, ge=1, le=14)


NoteBody = Annotated[str, StringConstraints(strip_whitespace=True),
                     Field(min_length=1, max_length=500, pattern=r"^[^\x00]*$")]


class Note(DayInput):
    body: NoteBody
    sweet: Sweet | None = None


class Offer(DayInput):
    attempt: int = Field(strict=True, ge=1, le=8)
    catalog_id: str | None = Field(None, max_length=64)
    custom: Annotated[str, StringConstraints(strip_whitespace=True),
                      Field(min_length=1, max_length=300, pattern=r"^[^\x00]*$")] | None = None


class Decision(Input):
    id: MissionId
    decision: Literal["accept", "reject", "protect"]


class Rating(Input):
    id: MissionId
    rating: int = Field(strict=True, ge=1, le=5)


class EvidenceRating(Rating):
    photo_revision: MissionId | None = None


class SecondReviewResult(BaseModel):
    status: Literal["pending", "completed", "expired"]
    rating: int | None
    definitive: int
    deadline: datetime | None = None


class AnonymousReview(BaseModel):
    id: str
    deadline: datetime
    prompt: Prompt


class Mission(BaseModel):
    deadline: datetime | None = None
    replace_until: datetime | None = None
    photo_revision: str | None = None
    id: str
    day: int
    prompt: Prompt
    status: Literal["offered", "accepted", "rejected", "protected", "submitted",
                    "rated", "auto_rated", "expired"]
    rating: int | None


class PhotoTarget(Input):
    id: MissionId


class Report(Input):
    kind: Literal["mission", "photo", "note", "comment", "final_note"]
    ref: Annotated[str, Field(pattern=r"^([a-f0-9]{32}|[1-9]|1[0-4])$")]
    reason: Literal["unsafe", "sexual", "abuse", "privacyRisk", "otherRisk"] = "otherRisk"


class Resolution(Input):
    id: MissionId
    action: Literal["dismiss", "remove", "warn", "expel"]
    confirmed: bool = Field(False, strict=True)


class Case(BaseModel):
    id: str
    kind: str
    reason: str
    content: Prompt


class GalleryPhoto(BaseModel):
    id: str
    day: int | None
    nickname: str
    avatar: str


GalleryReaction = Literal["angry", "sick", "heart", "laugh", "confused"]


class ReactToPhoto(PhotoTarget):
    reaction: GalleryReaction | None


class PostGalleryComment(PhotoTarget):
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300, pattern=r"^[^\x00]*$")]


class GalleryComment(BaseModel):
    id: str
    body: str
    own: bool


class GalleryInteractions(BaseModel):
    counts: dict[GalleryReaction, int] = Field(default_factory=dict)
    reaction: GalleryReaction | None = None
    comments: list[GalleryComment] = Field(default_factory=list)


class GalleryEntry(GalleryPhoto, GalleryInteractions):
    image_version: str | None = None


class Ballot(Input):
    guess: MissionId | None = None
    favorite: MissionId | None = None


class FinaleSchedule(Input):
    vote_close_time: time | None = None
    reveal_time: time

    @model_validator(mode="after")
    def local_minutes(self):
        if any(value.tzinfo or value.second or value.microsecond
               for value in (self.vote_close_time, self.reveal_time) if value is not None):
            raise ValueError("local minutes required")
        return self


class FinalNoteInput(Input):
    recipient: MissionId
    body: NoteBody
    sweet: Sweet | None = None


class FinalNote(BaseModel):
    id: str
    body: str
    sweet: Sweet | None = None


class FinalNotePage(BaseModel):
    notes: list[FinalNote]
    has_more: bool


class ReceivedGift(BaseModel):
    final_id: str | None
    day: int
    sweet: Sweet | None


class ReceivedNote(ReceivedGift):
    body: str


class ReceivedNotePage(BaseModel):
    notes: list[ReceivedNote]
    count: int
    page: int
    pages: int


class AwardNomination(BaseModel):
    category: str
    kind: Literal["positive", "joke"]
    rank: int
    metric: float
    winner: bool
    points: int


class Standing(BaseModel):
    player: str
    recipient: str | None
    rank: int
    score: int
    notes: int = 0
    assigned: int = 0
    completed: int = 0
    declined: int = 0
    rejected_by_friend: int = 0
    committed_days: int = 0
    unfinished: int = 0
    missed: int = 0
    favorites: int = 0
    mean_rating: float | None = None
    awards: list[str] = Field(default_factory=list)
    award_results: list[AwardNomination] = Field(default_factory=list)


class Finale(BaseModel):
    reveal: datetime
    voting_closes: datetime
    upload_until: datetime
    expires: datetime
    voting: bool
    can_guess: bool
    can_upload: bool
    album_open: bool
    can_send_notes: bool
    notes_sent: int
    note_limit: int
    ballot: Ballot | None = None
    standings: list[Standing] | None = None
    published: bool = False


class CompensationMission(BaseModel):
    id: str
    day: int
    prompt: Prompt
    status: Literal["offered", "submitted", "rated", "auto_rated", "expired"]
    deadline: datetime | None
    rating: int | None
    has_photo: bool
    replace_until: datetime | None = None
    photo_revision: str | None = None


AssignmentBlock = Literal["day_closed", "taskUnavailable", "missionRecipientRejectionLimit",
                          "missionAssignmentLimit", "missionAttemptLimit"]


class BonusOffer(Input):
    player_id: MissionId
    catalog_id: str | None = None
    custom: Annotated[str, StringConstraints(strip_whitespace=True), Field(min_length=1, max_length=300)] | None = None


class MissionLimits(BaseModel):
    assigned: int
    assignments: int
    assignment_block: AssignmentBlock | None
    completions_left: int
    rejections_left: int


class Play(BaseModel):
    mission_limits: MissionLimits
    bonus: list[CompensationMission] = Field(default_factory=list)
    bonus_reviews: list[AnonymousReview] = Field(default_factory=list)
    bonus_choices: dict[str, Prompt] = Field(default_factory=dict)
    compensation: list[CompensationMission]
    compensation_reviews: list[AnonymousReview]
    compensation_checkpoint: datetime | None
    review_requests: dict[str, datetime]
    review_results: dict[str, SecondReviewResult]
    assigned_reviews: list[AnonymousReview]
    finale: Finale | None
    gallery: list[GalleryPhoto]
    cases: list[Case] | None
    warnings: list[str]
    hidden_photos: list[str]
    day: int
    cutoff: datetime
    score: int
    sent_note: bool
    received_notes: list[Note]
    sent_notes: list[Note]
    sent: list[Mission]
    received: list[Mission]
    next_attempt: int | None
    choices: dict[str, Prompt]
    suggestion: str | None


class Dashboard(BaseModel):
    settings: Settings
    state: Literal["lobby", "scheduled", "active", "ended"]
    me: str
    wishlist: str
    members: list[Member]
    invite: str | None
    recipient: Profile | None
    play: Play | None = None
