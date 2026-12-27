from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class DatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT / ".env", extra="ignore", hide_input_in_errors=True
    )
    mongodb_uri: SecretStr = SecretStr("mongodb://127.0.0.1:27018/?replicaSet=rs0")
    mongodb_password: SecretStr = SecretStr("")
    mongodb_database: str = "twiggy"


class WebSettings(DatabaseSettings):
    render_external_url: str | None = None
    oauth_origin: str = "http://localhost:8000"
    oauth_redirect_uris: list[str] = []
    oauth_open_registration: bool = False
    enable_eval: bool = True
    order_simulation_speed: float = Field(1, gt=0, allow_inf_nan=False)
    travel_kmph: float = Field(25, gt=0, allow_inf_nan=False)
    allowed_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    jwt_secret: SecretStr = Field(min_length=32)
    jwt_algorithm: Literal["HS256"] = "HS256"
    access_token_expire_minutes: int = Field(30, gt=0)
    refresh_token_expire_days: int = Field(14, gt=0)
    environment: Literal["development", "production", "test"] = "development"

    @model_validator(mode="after")
    def configure_public_origin(self):
        if self.environment == "production":
            if self.render_external_url and "oauth_origin" not in self.model_fields_set:
                self.oauth_origin = self.render_external_url.rstrip("/")
            if "allowed_origins" not in self.model_fields_set:
                self.allowed_origins = [self.oauth_origin.rstrip("/")]
            if "enable_eval" not in self.model_fields_set:
                self.enable_eval = False
        return self


class Settings(WebSettings):
    frontend_url: str = "http://localhost:5173"
    backend_url: str = "http://localhost:8000"
