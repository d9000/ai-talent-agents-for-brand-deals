from pydantic import BaseModel, ConfigDict


class SystemInfoResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    version: str
    environment: str
