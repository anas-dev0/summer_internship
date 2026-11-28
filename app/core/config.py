from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # --- General ---
    PROJECT_NAME: str = "FastAPI Boilerplate"
    API_V1_PREFIX: str = "/api/v1"
    ENVIRONMENT: str = "local"  # local | staging | production
    DEBUG: bool = True
    # Conversation memory, in Gemini tokens (see app/services/conversation_context.py).
    CONVERSATION_CONTEXT_MAX_TOKENS: int = 32000
    CONVERSATION_SUMMARIZE_AT: float = 0.9   # summarise when the context is 90% full...
    CONVERSATION_SUMMARIZE_TO: float = 0.5   # ...until recent history + prompt fit in 50%
    CONVERSATION_SUMMARY_CHUNK_TOKENS: int = 12000  # history tokens per summarisation call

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

    # --- LLM models ("provider:model", see app/services/llm.py) ---
    # Chat agent (answers, 2-3 calls per question): the high-volume model.
    CHAT_MODEL: str = "google_genai:gemini-2.5-flash"
    # Extra models users may pick in the chat UI (comma-separated provider:model).
    # CHAT_MODEL is always included and is the default.
    CHAT_MODELS: str = ""
    # Small background tasks (conversation summaries, titles). Each model has
    # its own free-tier quota, e.g. "google_genai:gemini-2.5-flash-lite".
    UTILITY_MODEL: str = "google_genai:gemini-2.5-flash"
    # Gemini double-check of the extracted Markdown during ingestion (1 call per
    # document). Can be disabled, e.g. for clean digital benchmark corpora.
    VERIFY_EXTRACTION: bool = True
    # Ingestion verification stays on Gemini: it needs native PDF/image input.
    VERIFICATION_MODEL: str = "gemini-2.5-flash"
    # Key / endpoint for a non-Gemini provider (Mistral, Groq, OpenAI-compatible).
    # Provider keys (only needed for the providers you enable).
    MISTRAL_API_KEY: str = ""
    GROQ_API_KEY: str = ""
    OPENAI_API_KEY: str = ""
    # Fallback key for a non-Gemini provider, and base URL for an
    # OpenAI-compatible API (OpenRouter, Cerebras, GitHub Models, ...).
    LLM_API_KEY: str = ""
    LLM_BASE_URL: str = ""
    # Ollama server URL (no API key). From inside Docker, a server running on
    # the host is reachable at http://host.docker.internal:11434.
    OLLAMA_BASE_URL: str = ""
    # Client-side requests/minute per model name, e.g.
    # "gemini-2.5-flash=10,gemini-2.5-flash-lite=15" (unlisted models: unlimited).
    LLM_RPM_LIMITS: str = ""

    HUGGING_FACE_TOKEN: str

    # --- Observability (Langfuse) ---
    # Tracing is disabled when the keys are empty.
    LANGFUSE_PUBLIC_KEY: str = ""
    LANGFUSE_SECRET_KEY: str = ""
    LANGFUSE_HOST: str = "https://cloud.langfuse.com"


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
    def llm_rpm_limits(self) -> dict[str, float]:
        limits = {}
        for item in self.LLM_RPM_LIMITS.split(","):
            if "=" in item:
                model, value = item.split("=", 1)
                limits[model.strip()] = float(value)
        return limits

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.BACKEND_CORS_ORIGINS.split(",") if origin.strip()]

 


    model_config = SettingsConfigDict(env_file=".env", case_sensitive=True, extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
