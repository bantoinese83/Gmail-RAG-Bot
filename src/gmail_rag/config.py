import os
from typing import Optional
from dotenv import load_dotenv

load_dotenv()


class Config:
    """Centralized configuration management"""

    # Gmail API
    GMAIL_CREDENTIALS_PATH: str = os.getenv(
        "GMAIL_CREDENTIALS_PATH", "credentials.json"
    )
    GMAIL_TOKEN_PATH: str = os.getenv("GMAIL_TOKEN_PATH", "token.json")

    # Gemini API
    GEMINI_API_KEY: Optional[str] = os.getenv("GEMINI_API_KEY")

    # File Search Store
    DEFAULT_STORE_NAME: str = os.getenv("DEFAULT_STORE_NAME", "gmail-rag-store")
    MAX_FILE_SIZE: int = int(
        os.getenv("MAX_FILE_SIZE", str(100 * 1024 * 1024))
    )  # 100MB
    MAX_EMAIL_SIZE: int = int(
        os.getenv("MAX_EMAIL_SIZE", str(25 * 1024 * 1024))
    )  # 25MB

    # Retry configuration
    MAX_RETRIES: int = int(os.getenv("MAX_RETRIES", "3"))
    RETRY_DELAY: int = int(os.getenv("RETRY_DELAY", "2"))
    RETRY_MAX_DELAY: int = int(os.getenv("RETRY_MAX_DELAY", "60"))

    # Timeout configuration
    REQUEST_TIMEOUT: int = int(os.getenv("REQUEST_TIMEOUT", "30"))
    OPERATION_TIMEOUT: int = int(os.getenv("OPERATION_TIMEOUT", "300"))  # 5 minutes
    OPERATION_CHECK_INTERVAL: int = int(os.getenv("OPERATION_CHECK_INTERVAL", "5"))

    # Email fetching
    MAX_EMAILS_PER_BATCH: int = int(os.getenv("MAX_EMAILS_PER_BATCH", "100"))
    MAX_EMAILS_TOTAL: int = int(os.getenv("MAX_EMAILS_TOTAL", "1000"))
    EMAIL_FETCH_PAGE_SIZE: int = int(os.getenv("EMAIL_FETCH_PAGE_SIZE", "100"))

    # Query limits
    MAX_QUESTION_LENGTH: int = int(os.getenv("MAX_QUESTION_LENGTH", "10000"))

    # Logging
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
    LOG_FILE: Optional[str] = os.getenv("LOG_FILE")

    # Chunking configuration
    CHUNK_MAX_TOKENS: int = int(os.getenv("CHUNK_MAX_TOKENS", "500"))
    CHUNK_OVERLAP_TOKENS: int = int(os.getenv("CHUNK_OVERLAP_TOKENS", "50"))

    @classmethod
    def validate(cls) -> list[str]:
        """Validate configuration and return list of errors"""
        errors = []

        if not cls.GEMINI_API_KEY:
            errors.append("GEMINI_API_KEY is required")

        if not os.path.exists(cls.GMAIL_CREDENTIALS_PATH):
            errors.append(
                f"Gmail credentials file not found: {cls.GMAIL_CREDENTIALS_PATH}"
            )

        if cls.MAX_RETRIES < 1:
            errors.append("MAX_RETRIES must be at least 1")

        if cls.RETRY_DELAY < 1:
            errors.append("RETRY_DELAY must be at least 1")

        if cls.RETRY_MAX_DELAY < cls.RETRY_DELAY:
            errors.append("RETRY_MAX_DELAY must be greater than or equal to RETRY_DELAY")

        if cls.MAX_FILE_SIZE <= 0:
            errors.append("MAX_FILE_SIZE must be positive")

        if cls.MAX_EMAIL_SIZE <= 0:
            errors.append("MAX_EMAIL_SIZE must be positive")

        if cls.REQUEST_TIMEOUT <= 0:
            errors.append("REQUEST_TIMEOUT must be positive")

        if cls.OPERATION_TIMEOUT <= 0:
            errors.append("OPERATION_TIMEOUT must be positive")

        if cls.OPERATION_CHECK_INTERVAL <= 0:
            errors.append("OPERATION_CHECK_INTERVAL must be positive")

        if cls.MAX_EMAILS_TOTAL <= 0:
            errors.append("MAX_EMAILS_TOTAL must be positive")

        if cls.EMAIL_FETCH_PAGE_SIZE <= 0:
            errors.append("EMAIL_FETCH_PAGE_SIZE must be positive")

        if cls.MAX_QUESTION_LENGTH <= 0:
            errors.append("MAX_QUESTION_LENGTH must be positive")

        if cls.CHUNK_MAX_TOKENS <= 0:
            errors.append("CHUNK_MAX_TOKENS must be positive")

        if cls.CHUNK_OVERLAP_TOKENS < 0:
            errors.append("CHUNK_OVERLAP_TOKENS must be non-negative")

        if cls.CHUNK_OVERLAP_TOKENS >= cls.CHUNK_MAX_TOKENS:
            errors.append("CHUNK_OVERLAP_TOKENS must be less than CHUNK_MAX_TOKENS")

        return errors

    @classmethod
    def get_gemini_api_key(cls) -> str:
        """Get Gemini API key with validation"""
        if not cls.GEMINI_API_KEY:
            raise ValueError("GEMINI_API_KEY not set in environment or .env file")
        return cls.GEMINI_API_KEY

