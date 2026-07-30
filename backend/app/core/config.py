from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_ROOT.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Smart Rental Tracking System"
    database_url: str = f"sqlite:///{BACKEND_ROOT / 'data' / 'rental.db'}"
    dataset_path: Path = REPO_ROOT / "rental_tracking_dataset.csv"
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]


settings = Settings()
