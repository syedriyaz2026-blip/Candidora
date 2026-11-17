from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Status = Literal["OPEN", "IN_PROGRESS", "WAITING_ON_REQUESTER", "RESOLVED", "CLOSED"]
Priority = Literal["LOW", "NORMAL", "HIGH"]
Category = Literal["ACCOUNT", "APPLICATION", "EMPLOYMENT", "TECHNICAL", "OTHER"]
Body = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=10000)]
Identifier = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=36)]
Slug = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=180, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")]
ArticleStatus = Literal["DRAFT", "IN_REVIEW", "PUBLISHED", "ARCHIVED"]
Visibility = Literal["TENANT", "PUBLIC"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class TicketCreate(Input):
    subject: str = Field(min_length=3, max_length=160)
    description: Body
    category: Category = "OTHER"
    priority: Priority = "NORMAL"


class VersionedInput(Input):
    expected_version: int = Field(ge=1, strict=True)


class ReplyCreate(VersionedInput):
    body: Body


class Assignment(VersionedInput):
    assigned_to_id: Identifier | None


class Transition(VersionedInput):
    status: Status
    reason: str = Field(min_length=3, max_length=1000)


class KnowledgeArticleCreate(Input):
    title: str = Field(min_length=3, max_length=180)
    slug: Slug
    category: str = Field(default="GENERAL", min_length=2, max_length=60)
    summary: str = Field(default="", max_length=320)
    body: Body
    visibility: Visibility = "TENANT"


class KnowledgeArticleVersionCreate(Input):
    summary: str = Field(default="", max_length=320)
    body: Body


class SlaPolicyInput(Input):
    priority: Priority
    response_minutes: int = Field(ge=1, le=100000)
    resolution_minutes: int = Field(ge=1, le=200000)
    active: bool = True


class FeedbackInput(Input):
    rating: int = Field(ge=1, le=5, strict=True)
    comment: str = Field(default="", max_length=1000)


TRANSITIONS: dict[str, tuple[str, ...]] = {
    "OPEN": ("IN_PROGRESS", "RESOLVED"),
    "IN_PROGRESS": ("WAITING_ON_REQUESTER", "RESOLVED"),
    "WAITING_ON_REQUESTER": ("IN_PROGRESS", "RESOLVED"),
    "RESOLVED": ("OPEN", "CLOSED"),
    "CLOSED": ("OPEN",),
}
