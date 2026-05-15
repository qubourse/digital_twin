from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.services.knowledge.constants import EMBEDDING_DIMENSIONS


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Digital Twin API"
    app_version: str = "0.1.0"
    app_env: str = Field(default="development", validation_alias="APP_ENV")
    log_level: str = Field(default="INFO", validation_alias="LOG_LEVEL")

    otel_enabled: bool = Field(default=False, validation_alias="OTEL_ENABLED")
    otel_service_name: str = Field(
        default="digitaltwin-api",
        validation_alias="OTEL_SERVICE_NAME",
    )
    otel_exporter_otlp_endpoint: str = Field(
        default="http://otel-collector:4317",
        validation_alias="OTEL_EXPORTER_OTLP_ENDPOINT",
    )
    otel_traces_sampler_arg: float = Field(
        default=1.0,
        validation_alias="OTEL_TRACES_SAMPLER_ARG",
        description="Ratio d'échantillonnage des traces (0.0–1.0).",
    )

    database_url: str | None = Field(
        default=None,
        validation_alias="DATABASE_URL",
        description="PostgreSQL async (postgresql+asyncpg://…). Requis pour persister le chat.",
    )

    openai_api_key: str | None = Field(default=None, validation_alias="OPENAI_API_KEY")
    openai_base_url: str = Field(
        default="https://api.openai.com/v1",
        validation_alias="OPENAI_BASE_URL",
    )
    openai_model: str = Field(default="gpt-4o-mini", validation_alias="OPENAI_MODEL")

    cors_origins: str = Field(
        default=(
            "http://localhost:5173,http://localhost:8081,"
            "http://127.0.0.1:5173,http://127.0.0.1:8081,"
        ),
        validation_alias="CORS_ORIGINS",
        description="Origines autorisées pour le navigateur (séparées par des virgules).",
    )

    knowledge_max_upload_bytes: int = Field(
        default=10 * 1024 * 1024,
        validation_alias="KNOWLEDGE_MAX_UPLOAD_BYTES",
        description="Taille max des fichiers / images importés (octets).",
    )

    chat_knowledge_enabled: bool = Field(
        default=True,
        validation_alias="CHAT_KNOWLEDGE_ENABLED",
        description="Injecter les extraits knowledge pertinents dans le prompt chat.",
    )
    chat_knowledge_top_k: int = Field(
        default=5,
        ge=1,
        le=20,
        validation_alias="CHAT_KNOWLEDGE_TOP_K",
        description="Nombre max de chunks injectés par message.",
    )
    chat_knowledge_max_context_chars: int = Field(
        default=8_000,
        ge=500,
        le=100_000,
        validation_alias="CHAT_KNOWLEDGE_MAX_CONTEXT_CHARS",
        description="Taille max du bloc connaissance dans le prompt système.",
    )

    openai_embedding_model: str = Field(
        default="text-embedding-3-small",
        validation_alias="OPENAI_EMBEDDING_MODEL",
        description="Modèle d'embedding OpenAI (ex. text-embedding-3-small).",
    )
    embedding_dimensions: int = Field(
        default=EMBEDDING_DIMENSIONS,
        ge=256,
        le=3072,
        validation_alias="EMBEDDING_DIMENSIONS",
        description="Dimension des vecteurs ; doit correspondre à la migration pgvector.",
    )
    chat_knowledge_vector_enabled: bool = Field(
        default=True,
        validation_alias="CHAT_KNOWLEDGE_VECTOR_ENABLED",
        description="Recherche sémantique pgvector dans le chat (repli lexical si désactivé ou indisponible).",
    )

    chat_memory_enabled: bool = Field(
        default=True,
        validation_alias="CHAT_MEMORY_ENABLED",
        description="Injecter la mémoire long terme pertinente dans le prompt chat.",
    )
    chat_memory_top_k: int = Field(
        default=3,
        ge=1,
        le=10,
        validation_alias="CHAT_MEMORY_TOP_K",
        description="Nombre max d'entrées mémoire injectées par message.",
    )
    chat_memory_max_context_chars: int = Field(
        default=2_500,
        ge=300,
        le=50_000,
        validation_alias="CHAT_MEMORY_MAX_CONTEXT_CHARS",
        description="Taille max du bloc mémoire dans le prompt système.",
    )
    chat_memory_vector_enabled: bool = Field(
        default=True,
        validation_alias="CHAT_MEMORY_VECTOR_ENABLED",
        description="Recherche sémantique pgvector pour la mémoire (repli lexical sinon).",
    )

    chat_history_enabled: bool = Field(
        default=True,
        validation_alias="CHAT_HISTORY_ENABLED",
        description="Inclure l'historique user/assistant de la conversation dans l'appel LLM.",
    )
    chat_history_max_messages: int = Field(
        default=50,
        ge=2,
        le=200,
        validation_alias="CHAT_HISTORY_MAX_MESSAGES",
        description="Nombre max de messages (user + assistant) envoyés au modèle.",
    )
    chat_history_max_chars: int = Field(
        default=32_000,
        ge=1_000,
        le=200_000,
        validation_alias="CHAT_HISTORY_MAX_CHARS",
        description="Taille max cumulée de l'historique conversationnel (hors prompt système).",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
