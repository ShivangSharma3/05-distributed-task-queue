from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Job(BaseModel):
    model_config = ConfigDict(extra="forbid")
    task: Literal["analyze", "slug", "unique-lines"]
    text: str = Field(min_length=1, max_length=10000)
    delay: int = Field(default=0, ge=0, le=86400)
    duration: int = Field(default=2, ge=0, le=10)
    fail_first: int = Field(default=0, ge=0, le=5)
    max_attempts: int = Field(default=3, ge=1, le=5)


class Worker(BaseModel):
    name: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,40}$")


class Report(BaseModel):
    lease: str
    result: str | None = Field(default=None, max_length=50000)
    error: str | None = Field(default=None, max_length=500)
