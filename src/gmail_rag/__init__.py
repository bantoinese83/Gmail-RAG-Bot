"""Gmail RAG Bot - Query your emails using AI"""

__version__ = "0.1.0"

from gmail_rag.config import Config
from gmail_rag.logger import get_logger, setup_logger
from gmail_rag.rag_bot import GmailRAGBot, GmailRAGBotError
from gmail_rag.gmail_client import GmailClient, GmailClientError
from gmail_rag.file_search_manager import FileSearchManager, FileSearchError
from gmail_rag.ui import (
    Spinner,
    print_error,
    print_info,
    print_panel,
    print_response,
    print_success,
    print_warning,
)

__all__ = [
    "Config",
    "get_logger",
    "setup_logger",
    "GmailRAGBot",
    "GmailRAGBotError",
    "GmailClient",
    "GmailClientError",
    "FileSearchManager",
    "FileSearchError",
    "Spinner",
    "print_error",
    "print_info",
    "print_panel",
    "print_response",
    "print_success",
    "print_warning",
]

