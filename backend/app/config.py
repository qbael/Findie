from pydantic import SecretStr
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://findie:findie_local@localhost:5432/findie"
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    r2_account_id: str = ""
    r2_access_key_id: SecretStr = SecretStr("")
    r2_secret_access_key: SecretStr = SecretStr("")
    r2_bucket_name: str = ""


settings = Settings()
