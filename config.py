import os
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent


def load_env_file() -> None:
    env_path = BASE_DIR / ".env"
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


load_env_file()


def get_db_settings(include_database: bool = True) -> dict:
    settings = {
        "host": os.getenv("DB_HOST", "127.0.0.1"),
        "port": int(os.getenv("DB_PORT", "3306")),
        "user": os.getenv("DB_USER", "root"),
        "password": os.getenv("DB_PASSWORD", ""),
    }
    if include_database:
        settings["database"] = os.getenv("DB_NAME", "flashcards_app")
    return settings


def get_app_settings() -> dict:
    return {
        "db_name": os.getenv("DB_NAME", "flashcards_app"),
        "debug": os.getenv("FLASK_DEBUG", "false").lower() == "true",
        "jwt_secret": os.getenv("JWT_SECRET", "change-this-development-secret"),
        "jwt_exp_hours": int(os.getenv("JWT_EXP_HOURS", "12")),
    }
