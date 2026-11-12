from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Status = Literal["OPEN", "IN_PROGRESS", "WAITING_ON_REQUESTER", "RESOLVED", "CLOSED"]
Priority = Literal["LOW", "NORMAL", "HIGH"]
Category = Literal["ACCOUNT", "APPLICATION", "EMPLOYMENT", "TECHNICAL", "OTHER"]
Body = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=10000)]
Identifier = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=36)]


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


TRANSITIONS: dict[str, tuple[str, ...]] = {
    "OPEN": ("IN_PROGRESS", "RESOLVED"),
    "IN_PROGRESS": ("WAITING_ON_REQUESTER", "RESOLVED"),
    "WAITING_ON_REQUESTER": ("IN_PROGRESS", "RESOLVED"),
    "RESOLVED": ("OPEN", "CLOSED"),
    "CLOSED": ("OPEN",),
}
