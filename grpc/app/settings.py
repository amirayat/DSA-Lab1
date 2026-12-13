"""
app/settings.py
Loads configuration from environment variables (.env).
"""
import os
from dotenv import load_dotenv

load_dotenv()


def _env(name: str) -> str:
    v = os.environ.get(name)
    if not v:
        raise ValueError(f"Missing environment variable: {name}")
    return v


class Settings:
    # PostgreSQL
    POSTGRES_HOST = _env("POSTGRES_HOST")
    POSTGRES_PORT = int(os.environ.get("POSTGRES_PORT", "5432"))
    POSTGRES_DB = _env("POSTGRES_DB")
    POSTGRES_USER = _env("POSTGRES_USER")
    POSTGRES_PASSWORD = _env("POSTGRES_PASSWORD")

    # Blob
    BLOB_CONNECTION_STRING = _env("BLOB_CONNECTION_STRING")
    BLOB_CONTAINER_NAME = _env("BLOB_CONTAINER_NAME")

    # gRPC
    GRPC_PORT = int(os.environ.get("GRPC_PORT", "50051"))


settings = Settings()