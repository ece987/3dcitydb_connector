from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    db_url: str  # e.g. postgresql://user:pass@localhost:5432/citydb
    host: str = "0.0.0.0"
    port: int = 8000
    collection_id: str = "buildings"
    # Height system for a 2D database CRS (Lyon: 3946 has no z). Set -> coordRefSys = [horizontal, vertical]
    vertical_srid: int | None = None

    class Config:
        env_file = ".env"
        env_ignore_empty = True  # VERTICAL_SRID= (empty) means "not set", not an invalid number

settings = Settings()