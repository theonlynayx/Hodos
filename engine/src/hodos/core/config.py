"""Settings passed by the desktop over the private startup pipe."""

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, SecretStr, field_validator

LOOPBACK = "127.0.0.1"
type AppOrigin = Literal["http://127.0.0.1:1420", "http://tauri.localhost", "tauri://localhost"]


class EngineSettings(BaseModel):
    """Validate startup parameters without exposing the credential in diagnostics."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    origin: AppOrigin
    token: SecretStr

    @field_validator("token")
    @classmethod
    def validate_token(cls, value: SecretStr) -> SecretStr:
        if not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", value.get_secret_value()):
            raise ValueError("Invalid session credential format")
        return value
