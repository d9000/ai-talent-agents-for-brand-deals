from dataclasses import dataclass
from typing import Literal
from uuid import UUID

ActingRole = Literal["brand", "creator"]


@dataclass(frozen=True, slots=True)
class Principal:
    session_id: UUID
    username: str
    acting_role: ActingRole
    acting_creator_id: UUID | None
    csrf_token: str
