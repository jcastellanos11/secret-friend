from datetime import date, time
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
    days: int = Field(ge=5, le=14, strict=True)
    capacity: int = Field(ge=4, le=20, strict=True)
    timezone: str = Field(max_length=100)
    start_date: date
    vote_time: time = time(18)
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
        if any(t.tzinfo or t.second or t.microsecond for t in (self.vote_time, self.reveal_time)):
            raise ValueError("local minutes required")
        if self.vote_time >= self.reveal_time:
            raise ValueError("schedule")
        if any(x is not None for x in (self.minimum, self.maximum, self.currency)):
            if (self.currency is None or self.minimum is None or not self.maximum
                    or self.minimum > self.maximum):
                raise ValueError("budget")
        return self


class Profile(Input):
    nickname: Nickname
    avatar: Literal["🦊", "🐼", "🐸", "🐙", "🦉", "🐯", "🐳", "🐝"]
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


class Dashboard(BaseModel):
    settings: Settings
    state: Literal["lobby", "scheduled", "active"]
    me: str
    wishlist: str
    members: list[Member]
    invite: str | None
    recipient: Profile | None
