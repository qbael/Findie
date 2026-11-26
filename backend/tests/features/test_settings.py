from subprocess import check_output

from config.backend.settings import Settings
from scripts.configure_ollama import write_env
from scripts.provision_database import connection_params


def test_hackathon_environment(monkeypatch):
    for key in (
        "DATABASE_URL", "SEARCH_DATABASE_URL", "MIGRATION_DATABASE_URL",
        "SEARCH_MIGRATION_DATABASE_URL", "DATABASE_RUNTIME_USER",
        "DATABASE_RUNTIME_PASSWORD", "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET",
        "R2_ENDPOINT", "R2_BUCKET_NAME", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY",
    ):
        monkeypatch.delenv(key, raising=False)
    for key, value in {
        "POSTGRES_USER": "findie",
        "POSTGRES_PORT": "5433",
        "POSTGRES_PASSWORD": "local-admin",
        "POSTGRES_APP_USER": "legacy_app",
        "POSTGRES_APP_PASSWORD": "app@local",
        "SEARCH_POSTGRES_DB": "legacy_search",
        "SEARCH_POSTGRES_USER": "legacy_index",
        "SEARCH_POSTGRES_PASSWORD": "index@local",
        "Authentication__Google__ClientId": "test-google-client",
        "Authentication__Google__ClientSecret": "test-google-secret",
        "Storage__Endpoint": "https://r2.example.test",
        "Storage__Bucket": "fixture-bucket",
        "Storage__AccessKeyId": "test-r2-key",
        "Storage__SecretAccessKey": "test-r2-secret",
        "AI_EMBEDDING_QUERY_INSTRUCTION": "",
    }.items():
        monkeypatch.setenv(key, value)

    settings = Settings()
    assert settings.google_client_id == "test-google-client"
    assert settings.google_client_secret.get_secret_value() == "test-google-secret"
    assert settings.r2_endpoint == "https://r2.example.test"
    assert settings.r2_bucket_name == "fixture-bucket"
    assert settings.r2_access_key_id.get_secret_value() == "test-r2-key"
    assert settings.r2_secret_access_key.get_secret_value() == "test-r2-secret"
    assert settings.query_instruction == ""

    business = connection_params(settings.database_url.get_secret_value())
    search = connection_params(settings.search_database_url.get_secret_value())
    assert (business["user"], business["password"], business["port"]) == (
        "legacy_app", "app@local", 5433,
    )
    assert (search["user"], search["password"], search["dbname"]) == (
        "legacy_index", "index@local", "legacy_search",
    )
    assert not settings.migration_database_url
    migration = settings.with_local_migration_urls()
    target = connection_params(migration.search_migration_database_url.get_secret_value())
    assert (target["user"], target["port"], target["dbname"]) == (
        "findie", 5433, "legacy_search",
    )

    explicit = Settings(database_url="postgresql+psycopg://runtime@example.test/findie")
    assert explicit.database_url.get_secret_value() == "postgresql+psycopg://runtime@example.test/findie"


def test_notebook_import_preserves_shell_environment(tmp_path):
    path = tmp_path / ".env"
    path.write_text("Storage__Bucket=fixture-bucket\nOLLAMA_API_KEY=old\n")
    token = "fixture'$`$(ignored)\\" + "x" * 32
    write_env(path, {"OLLAMA_API_KEY": token, "AI_EMBEDDING_QUERY_INSTRUCTION": ""})

    result = check_output([
        "sh", "-c", '. "$1"; printf "%s\\n" "$Storage__Bucket" "$OLLAMA_API_KEY" "$AI_EMBEDDING_QUERY_INSTRUCTION"',
        "sh", str(path),
    ], text=True)
    assert result.splitlines() == ["fixture-bucket", token, ""]
    assert path.stat().st_mode & 0o777 == 0o600
