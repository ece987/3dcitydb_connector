from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    db_url: str  # e.g. postgresql://user:pass@localhost:5432/citydb
    host: str = "0.0.0.0"
    port: int = 8000
    collection_id: str = "buildings"

    class Config:
        env_file = ".env"

settings = Settings()