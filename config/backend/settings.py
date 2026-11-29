from functools import lru_cache
from urllib.parse import urlsplit
import ipaddress
import secrets
import re

from pydantic import AliasChoices, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", populate_by_name=True)
    environment: str = "development"
    database_url: SecretStr = SecretStr(
        "postgresql+psycopg://findie:findie_local@localhost:5432/findie"
    )
    search_database_url: SecretStr = SecretStr(
        "postgresql+psycopg://findie:findie_local@localhost:5432/findie_search"
    )
    source_database_url: SecretStr = SecretStr("")
    source_search_database_url: SecretStr = SecretStr("")
    migration_database_url: SecretStr = SecretStr("")
    search_migration_database_url: SecretStr = SecretStr("")
    postgres_host: str = "127.0.0.1"
    postgres_port: int = 5432
    postgres_db: str = "findie"
    postgres_user: str = "findie"
    postgres_password: SecretStr = SecretStr("")
    database_runtime_user: str = Field(
        "findie_app",
        validation_alias=AliasChoices("DATABASE_RUNTIME_USER", "POSTGRES_APP_USER"),
    )
    database_runtime_password: SecretStr = Field(
        "",
        validation_alias=AliasChoices("DATABASE_RUNTIME_PASSWORD", "POSTGRES_APP_PASSWORD"),
    )
    search_postgres_db: str = "findie_search"
    search_postgres_user: str = ""
    search_postgres_password: SecretStr = SecretStr("")
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    session_secret: SecretStr = Field(
        default_factory=lambda: SecretStr(secrets.token_urlsafe(48))
    )
    session_hours: int = Field(default=12, ge=1, le=168)
    cookie_secure: bool = False
    google_client_id: str = Field(
        "",
        validation_alias=AliasChoices("GOOGLE_CLIENT_ID", "Authentication__Google__ClientId"),
    )
    google_client_secret: SecretStr = Field(
        "",
        validation_alias=AliasChoices("GOOGLE_CLIENT_SECRET", "Authentication__Google__ClientSecret"),
    )
    google_redirect_uri: str = "http://127.0.0.1:5173/api/auth/google/signin"
    admin_emails: str = ""
    maintenance_enabled: bool = True
    saved_search_interval_seconds: int = Field(default=3600, ge=1)
    r2_endpoint: str = Field(
        "", validation_alias=AliasChoices("R2_ENDPOINT", "Storage__Endpoint")
    )
    r2_account_id: str = ""
    r2_bucket_name: str = Field(
        "", validation_alias=AliasChoices("R2_BUCKET_NAME", "Storage__Bucket")
    )
    r2_access_key_id: SecretStr = Field(
        "", validation_alias=AliasChoices("R2_ACCESS_KEY_ID", "Storage__AccessKeyId")
    )
    r2_secret_access_key: SecretStr = Field(
        "", validation_alias=AliasChoices("R2_SECRET_ACCESS_KEY", "Storage__SecretAccessKey")
    )
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_api_key: SecretStr = SecretStr("")
    model_id: str = Field(
        default="qwen3-embedding:4b",
        validation_alias=AliasChoices("AI_EMBEDDING_MODEL", "MODEL_ID"),
    )
    revision: str = Field(
        default="", validation_alias=AliasChoices("AI_EMBEDDING_REVISION", "REVISION")
    )
    dimensions: int = Field(
        default=2048,
        ge=1,
        le=16000,
        validation_alias=AliasChoices("AI_EMBEDDING_DIMENSIONS", "DIMENSIONS"),
    )
    query_instruction: str = Field(
        "Given a Vietnamese lost-item description, retrieve matching found-item posts, preserving object details and precise finding locations.",
        validation_alias=AliasChoices(
            "AI_EMBEDDING_QUERY_INSTRUCTION", "QUERY_INSTRUCTION"
        ),
    )
    search_profile: str = Field(
        "text-description-v1",
        validation_alias=AliasChoices("AI_TEXT_SEARCH_PROFILE", "SEARCH_PROFILE"),
    )
    image_search_enabled: bool = Field(
        False,
        validation_alias=AliasChoices(
            "AI_IMAGE_SEARCH_ENABLED", "IMAGE_SEARCH_ENABLED"
        ),
    )
    image_search_profile: str = Field(
        "image-only-v1",
        validation_alias=AliasChoices(
            "AI_IMAGE_SEARCH_PROFILE", "IMAGE_SEARCH_PROFILE"
        ),
    )
    redaction_model: str = Field(
        "qwen3-vl:4b-instruct",
        validation_alias=AliasChoices("AI_REDACTION_MODEL", "REDACTION_MODEL"),
    )
    redaction_revision: str = Field(
        "", validation_alias=AliasChoices("AI_REDACTION_REVISION", "REDACTION_REVISION")
    )
    redaction_profile: str = "redact-v5"
    semantic_weight: float = Field(
        default=0.6,
        ge=0,
        le=1,
        validation_alias=AliasChoices("AI_SEARCH_SEMANTIC_WEIGHT", "SEMANTIC_WEIGHT"),
    )
    min_image_similarity: float = Field(
        default=0.6,
        ge=0,
        le=1,
        validation_alias=AliasChoices(
            "AI_SEARCH_MIN_IMAGE_SIMILARITY", "MIN_IMAGE_SIMILARITY"
        ),
    )
    min_text_similarity: float = Field(
        default=0.6,
        ge=0,
        le=1,
        validation_alias=AliasChoices(
            "AI_SEARCH_MIN_TEXT_SIMILARITY", "MIN_TEXT_SIMILARITY"
        ),
    )
    relative_score_ratio: float = Field(
        default=0.75,
        ge=0,
        le=1,
        validation_alias=AliasChoices(
            "AI_SEARCH_RELATIVE_SCORE_RATIO", "RELATIVE_SCORE_RATIO"
        ),
    )
    reranker_model: str = Field(
        "Qwen/Qwen3-VL-Reranker-2B",
        validation_alias=AliasChoices("AI_RERANKER_MODEL", "RERANKER_MODEL"),
    )
    reranker_revision: str = Field(
        "", validation_alias=AliasChoices("AI_RERANKER_REVISION", "RERANKER_REVISION")
    )
    rerank_min_image_score: float = Field(
        default=0.5,
        ge=0,
        le=1,
        validation_alias=AliasChoices(
            "AI_RERANK_MIN_IMAGE_SCORE", "RERANK_MIN_IMAGE_SCORE"
        ),
    )
    rerank_min_text_score: float = Field(
        default=0.5,
        ge=0,
        le=1,
        validation_alias=AliasChoices(
            "AI_RERANK_MIN_TEXT_SCORE", "RERANK_MIN_TEXT_SCORE"
        ),
    )

    def local_database_url(self, user: str, password: SecretStr, database: str) -> SecretStr:
        url = URL.create(
            "postgresql+psycopg",
            username=user,
            password=password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=database,
        )
        return SecretStr(url.render_as_string(hide_password=False))

    @model_validator(mode="after")
    def configure_local_runtime(self):
        if self.database_runtime_password and "database_url" not in self.model_fields_set:
            self.database_url = self.local_database_url(
                self.database_runtime_user, self.database_runtime_password, self.postgres_db
            )
        search_password = self.search_postgres_password or self.database_runtime_password
        if search_password and "search_database_url" not in self.model_fields_set:
            self.search_database_url = self.local_database_url(
                self.search_postgres_user or self.database_runtime_user,
                search_password,
                self.search_postgres_db,
            )
        return self

    def with_local_migration_urls(self):
        if (
            self.migration_database_url
            or self.search_migration_database_url
            or not self.postgres_password
        ):
            return self
        return self.model_copy(
            update={
                "migration_database_url": self.local_database_url(
                    self.postgres_user, self.postgres_password, self.postgres_db
                ),
                "search_migration_database_url": self.local_database_url(
                    self.postgres_user, self.postgres_password, self.search_postgres_db
                ),
            }
        )

    @field_validator("image_search_enabled", mode="before")
    @classmethod
    def parse_image_search_enabled(cls, value):
        if isinstance(value, str) and value.lower() not in {"true", "false"}:
            raise ValueError("AI_IMAGE_SEARCH_ENABLED must be true or false.")
        return value

    @model_validator(mode="after")
    def validate_endpoints(self):
        endpoint = urlsplit(self.ollama_base_url)
        try:
            local = (
                endpoint.hostname == "localhost"
                or ipaddress.ip_address(endpoint.hostname or "").is_loopback
            )
        except ValueError:
            local = False
        if (
            endpoint.scheme not in {"http", "https"}
            or not endpoint.hostname
            or endpoint.username
            or endpoint.password
            or endpoint.query
            or endpoint.fragment
        ):
            raise ValueError("Invalid inference gateway URL.")
        if not local and (
            endpoint.scheme != "https" or not self.ollama_api_key.get_secret_value()
        ):
            raise ValueError("Remote inference requires HTTPS and authentication.")
        for name in ("revision", "redaction_revision", "reranker_revision"):
            value = getattr(self, name)
            if value and not re.fullmatch(r"(?:sha256:)?[a-f0-9]{64}", value):
                raise ValueError("Model revisions must pin a SHA-256 fingerprint.")
        if self.environment == "production":
            if "session_secret" not in self.model_fields_set:
                raise ValueError(
                    "Production SESSION_SECRET must be explicitly configured."
                )
            if (
                not self.cookie_secure
                or len(self.session_secret.get_secret_value()) < 32
            ):
                raise ValueError(
                    "Production requires secure cookies and SESSION_SECRET of at least 32 characters."
                )
        return self

    def is_admin(self, email):
        return bool(
            email
            and email.strip().casefold()
            in {
                v.strip().casefold()
                for v in self.admin_emails.replace(";", ",").split(",")
                if v.strip()
            }
        )


@lru_cache
def get_settings():
    return Settings()
