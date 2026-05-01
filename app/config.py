from pydantic_settings import BaseSettings
from functools import lru_cache
import os

class Settings(BaseSettings):
    database_url: str = "sqlite:///./data/scrapper.db"
    headless_browser: bool = True
    browser_timeout: int = 30000  # ms
    delay_between_requests: float = 2.0
    debug: bool = True
    host: str = "0.0.0.0"
    port: int = 8000

    class Config:
        env_file = ".env"

@lru_cache()
def get_settings():
    return Settings()
