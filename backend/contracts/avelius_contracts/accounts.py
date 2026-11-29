"""V2 account, device session, enrollment and private authorization wire models."""
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, StringConstraints

from .models import Wire
from .v2 import Label

Role = Literal["educator", "learner"]
EmailInput = Annotated[str, StringConstraints(min_length=1, max_length=320)]
PASSWORD_MAXIMUM = 256
PasswordInput = Annotated[str, StringConstraints(min_length=1, max_length=PASSWORD_MAXIMUM)]
RefreshToken = Annotated[str, StringConstraints(min_length=1, max_length=512)]
InviteCode = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{32,128}$")]


class Login(Wire):
    email: EmailInput
    password: PasswordInput


class Register(Login):
    display_name: Label


class Account(Wire):
    id: UUID
    subject: str
    role: Role
    display_name: Label
    email: EmailInput


class AccountSession(Wire):
    account: Account


class LearnerSession(AccountSession):
    access_token: str
    access_expires_at: datetime
    refresh_token: RefreshToken


class LearnerLogout(Wire):
    refresh_token: RefreshToken


class LearnerRefresh(LearnerLogout):
    operation_id: UUID


class CreateCourse(Wire):
    title: Label
    summary: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] = ""


class ChangeInvite(Wire):
    action: Literal["create", "replace"]


class CourseInvite(Wire):
    path_id: UUID
    code: InviteCode | None
    publication_id: UUID | None


class InviteRequest(Wire):
    code: InviteCode


class EnrollmentCourse(Wire):
    path_id: UUID
    title: Label
    publication_id: UUID | None
    enrolled: bool


class CourseCatalogue(Wire):
    courses: list[EnrollmentCourse]


class AuthorizationRequest(Wire):
    credential: Annotated[str, StringConstraints(min_length=1, max_length=16384)]
    kind: Literal["studio", "learner", "legacy"]
    role: Role | None = None
    path_id: UUID | None = None
    case_id: UUID | None = None
    allow_pending_end: bool = False
    write: bool = False
    include_archive: bool = False
    include_course_roster: bool = Field(default=False, exclude_if=lambda include: not include)


class CourseMember(Wire):
    subject: str
    display_name: Label


class AuthorizationResult(Wire):
    subject: str
    role: Role
    account_id: UUID | None = None
    case_ids: tuple[UUID, ...] = ()
    course_roster: list[CourseMember] = Field(default_factory=list, exclude_if=lambda roster: not roster)
