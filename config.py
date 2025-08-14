from pydantic_settings import BaseSettings
from pathlib import Path

class Settings(BaseSettings):
    # Qdrant Settings
    QDRANT_URL: str
    QDRANT_COLLECTION: str = "dol_project_qdrant_db"

    # Model Settings
    EMBED_MODEL_NAME: str
    RERANKER_MODEL_NAME: str
    RERANKER_SCORE_THRESHOLD: float = 0.30

    # LLM Settings
    LLM_API_BASE: str
    LLM_API_KEY: str
    LLM_MODEL_NAME: str = 'google/gemma-3-27b-it'
    LLM_CONTEXT_WINDOW: int = 15000
    LLM_MAX_NEW_TOKENS: int = 8000
    LLM_TEMPERATURE: float = 0.2

    # Path Settings
    LOG_DIR: Path
    CSV_FOLDER_PATH: Path
    BM25_NODES_PATH: Path
    
    # Logger name
    LOGGER_NAME: str = "dol_debug_reraker_ai-din"

    class Config:
        env_file = ".env"
        env_file_encoding = 'utf-8'

settings = Settings()