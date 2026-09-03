from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # --- General ---
    PROJECT_NAME: str = "FastAPI Boilerplate"
    API_V1_PREFIX: str = "/api/v1"
    ENVIRONMENT: str = "local"  # local | staging | production
    DEBUG: bool = True
    CONVERSATION_CONTEXT_MAX_CHARS: int = 24000
    CONVERSATION_RECENT_CHARS: int = 12000
    CONVERSATION_SUMMARY_CHUNK_CHARS: int = 12000

    # --- Security ---
    SECRET_KEY: str = "change-me-in-production"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 1 day
    ALGORITHM : str 
    # --- CORS ---
    # Stored as a raw comma-separated string to avoid pydantic-settings'
    # automatic JSON parsing for list-typed env vars; use the
    # `cors_origins` property below to get a parsed list.
    BACKEND_CORS_ORIGINS: str = ""

    #seaweedfs
    S3_ENDPOINT: str
    S3_ACCESS_KEY: str
    S3_SECRET_KEY: str
    BUCKET_NAME: str

    #postgres
    POSTGRES_USER: str
    POSTGRES_PASSWORD: str
    POSTGRES_DB: str
    POSTGRES_PORT: str

    #paddle_ocr
    PADDLE_API_KEY: str


    #gemeni
    GEMENI_API_KEY: str

    HUGGING_FACE_TOKEN: str


    @property
    def DATABASE_URL(self):
        return (
            f"postgresql+asyncpg://{self.POSTGRES_USER}:"
            f"{self.POSTGRES_PASSWORD}@postgres:"
            f"{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )
    @property
    def DATABASE_URL_ALAMBIC(self):
        return (
            f"postgresql+asyncpg://{self.POSTGRES_USER}:"
            f"{self.POSTGRES_PASSWORD}@localhost:"
            f"{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )
        


    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.BACKEND_CORS_ORIGINS.split(",") if origin.strip()]

 


    model_config = SettingsConfigDict(env_file=".env", case_sensitive=True, extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
