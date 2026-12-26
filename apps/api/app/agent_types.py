"""Validated boundaries for one stateless preparation workflow."""
from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.documents import Document, Report
from app.tracker import Application

Mode = Literal["career", "interview", "application", "review"]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=600)]


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Mode
    application_id: UUID
    document_id: UUID | None = None

    @model_validator(mode="after")
    def selections(self):
        if (self.mode in ("career", "review")) != (self.document_id is not None):
            raise ValueError("Invalid document selection")
        return self


class Context(BaseModel):
    model_config = ConfigDict(frozen=True)
    mode: Mode
    application: Application
    document: Document | None = None


class Output(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class Interview(Output):
    technical: Text
    behavioural: Text
    objectives: list[Text] = Field(min_length=1, max_length=3)


class Plan(Output):
    steps: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1500)]] = Field(min_length=1, max_length=8)
    deadline: date | None
    interview_date: AwareDatetime | None


class Trace(Output):
    agent: Literal["coordinator", "career", "interview", "application"]
    status: Literal["ok", "insufficient_evidence"]
    duration_ms: int = Field(ge=0)


class Result(Output):
    career: Report | None = None
    interview: Interview | None = None
    application: Plan | None = None
    trace: list[Trace] = Field(min_length=2, max_length=4)
