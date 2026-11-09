from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")
    app_env: str = "development"
    database_url: str = "sqlite:///.runtime/dev.db"
    database_allowed_hosts: list[str] = Field(default_factory=lambda: ["localhost", "127.0.0.1", "::1"])
    db_pool_size: int = Field(default=20, ge=1, le=500)
    db_max_overflow: int = Field(default=40, ge=0, le=1000)
    db_pool_timeout: int = Field(default=30, ge=1, le=300)
    db_pool_recycle: int = Field(default=1800, ge=60, le=86400)
    db_echo: bool = False
    redis_url: str = "redis://127.0.0.1:28780/0"
    jwt_secret: str
    encryption_key: str
    frontend_origin: str = "http://localhost:28778"
    marketing_origin: str = "https://workforce-platform-marketing.design806349.chatgpt.site"
    allowed_hosts: list[str] = Field(default_factory=lambda: ["localhost", "127.0.0.1", "testserver"])
    cookie_secure: bool = False
    storage_path: Path = ROOT / ".runtime/uploads"
    storage_backend: str = "local"
    s3_bucket: str = ""
    s3_region: str = ""
    s3_endpoint: str = ""
    s3_access_key: str = ""
    s3_secret_key: str = ""
    allow_registration: bool = True
    max_upload_mb: int = 8
    antivirus_command: str = ""
    retention_enforcement_enabled: bool = False
    session_hours: int = 12
    session_idle_minutes: int = Field(default=30, ge=5, le=1440)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_from: str = ""
    smtp_tls: bool = True
    email_daily_limit: int = 30
    sms_provider: str = ""
    sms_api_url: str = ""
    sms_api_token: str = ""
    push_provider: str = ""
    push_api_url: str = ""
    push_api_token: str = ""
    google_client_id: str = ""
    google_client_secret: str = ""
    microsoft_client_id: str = ""
    microsoft_client_secret: str = ""
    microsoft_tenant: str = "common"
    rate_limit_enabled: bool = True
    rate_limit_default: int = 100
    rate_limit_window: int = 60
    rate_limit_burst: int = 20
    rate_limit_storage_uri: str = "redis://127.0.0.1:28780/0"
    require_admin_mfa: bool = False
    api_gateway_enabled: bool = False
    api_gateway_host: str = ""
    api_gateway_port: int = 8080

    @model_validator(mode="after")
    def secure_config(self):
        if len(self.jwt_secret) < 32:
            raise ValueError("JWT_SECRET must contain at least 32 characters")
        from cryptography.fernet import Fernet

        Fernet(self.encryption_key.encode())
        if not self.database_url.startswith("sqlite"):
            database_host = urlparse(self.database_url).hostname
            allowed_hosts = {host.strip().lower() for host in self.database_allowed_hosts if host.strip()}
            if database_host is None or database_host.lower() not in allowed_hosts:
                raise ValueError(
                    "This application defaults to local database hosts; remote hosts require explicit "
                    "DATABASE_ALLOWED_HOSTS configuration"
                )
        if self.app_env == "production":
            if not self.cookie_secure or not self.database_url.startswith("mysql"):
                raise ValueError("Production requires secure cookies and MySQL")
            if not self.frontend_origin.startswith("https://"):
                raise ValueError("Production requires an HTTPS origin")
            if self.storage_backend != "s3" or not self.s3_bucket or not self.s3_region:
                raise ValueError("Production requires configured S3-compatible object storage")
            if not self.antivirus_command.strip():
                raise ValueError("Production requires a configured antivirus scanner command")
            if self.rate_limit_storage_uri == "memory://":
                raise ValueError("Production requires shared Redis-backed rate limiting")
            if not self.allowed_hosts or "*" in self.allowed_hosts:
                raise ValueError("Production requires an explicit allowed host list")
            self.require_admin_mfa = True
        if not self.storage_path.is_absolute():
            self.storage_path = ROOT / self.storage_path
        return self


@lru_cache
def settings() -> Settings:
    return Settings()
