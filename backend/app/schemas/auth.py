from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=1, max_length=500)


class ActingAsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal["brand", "creator"]
    creator_id: UUID | None = None


class AuthContextResponse(BaseModel):
    username: str
    acting_role: Literal["brand", "creator"]
    acting_creator_id: UUID | None
    csrf_token: str


class StatusResponse(BaseModel):
    status: str
