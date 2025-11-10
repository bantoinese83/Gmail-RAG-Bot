import os
import tempfile
from typing import Optional
from dotenv import load_dotenv
from gmail_rag.gmail_client import GmailClient, GmailClientError
from gmail_rag.file_search_manager import FileSearchManager, FileSearchError
from gmail_rag.config import Config
from gmail_rag.logger import get_logger
from gmail_rag.ui import Spinner, print_success, print_error, print_warning, console

load_dotenv()
logger = get_logger(__name__)


class GmailRAGBotError(Exception):
    """Base exception for Gmail RAG Bot errors"""

    pass


class GmailRAGBot:
    def __init__(
        self,
        gemini_api_key: Optional[str] = None,
        credentials_path: Optional[str] = None,
    ):
        self.gemini_api_key = gemini_api_key or Config.get_gemini_api_key()
        if not self.gemini_api_key or not self.gemini_api_key.strip():
            raise ValueError(
                "GEMINI_API_KEY not found. Set it in .env or pass as argument."
            )

        logger.info("Initializing Gmail RAG Bot...")

        with Spinner("Initializing Gmail client..."):
            try:
                self.gmail_client = GmailClient(credentials_path=credentials_path)
                logger.info("Gmail client initialized")
            except GmailClientError as e:
                logger.error(f"Gmail client initialization failed: {e}")
                raise GmailRAGBotError(
                    f"Gmail client initialization failed: {e}"
                ) from e
            except Exception as e:
                logger.error(f"Unexpected error initializing Gmail client: {e}")
                raise GmailRAGBotError(
                    f"Unexpected error initializing Gmail client: {e}"
                ) from e

        with Spinner("Initializing Gemini client..."):
            try:
                self.file_search_manager = FileSearchManager(
                    api_key=self.gemini_api_key
                )
                logger.info("File search manager initialized")
            except FileSearchError as e:
                logger.error(f"File search manager initialization failed: {e}")
                raise GmailRAGBotError(
                    f"File search manager initialization failed: {e}"
                ) from e
            except Exception as e:
                logger.error(f"Unexpected error initializing file search manager: {e}")
                raise GmailRAGBotError(
                    f"Unexpected error initializing file search manager: {e}"
                ) from e

        self.store_initialized = False
        logger.info("Gmail RAG Bot initialized successfully")
        print_success("Gmail RAG Bot initialized")

    def initialize_store(
        self, store_name: Optional[str] = None, display_name: str = "gmail-rag-store"
    ):
        if not display_name or not display_name.strip():
            display_name = "gmail-rag-store"

        try:
            store_name_result = self.file_search_manager.get_or_create_store(
                store_name, display_name
            )
            logger.info(f"Using store: {store_name_result}")
            self.store_initialized = True
        except FileSearchError as e:
            raise GmailRAGBotError(f"Failed to initialize store: {e}")
        except Exception as e:
            raise GmailRAGBotError(f"Unexpected error initializing store: {e}")

    def sync_emails(
        self,
        max_emails: int = 100,
        query: Optional[str] = None,
        store_name: Optional[str] = None,
    ):
        if max_emails <= 0:
            raise ValueError("max_emails must be positive")

        if max_emails > Config.MAX_EMAILS_TOTAL:
            logger.warning(
                f"Large email count ({max_emails}). This may take a while..."
            )

        if not self.store_initialized:
            with Spinner("Initializing file search store..."):
                try:
                    self.initialize_store(store_name)
                    print_success("File search store initialized")
                except GmailRAGBotError:
                    raise
                except Exception as e:
                    raise GmailRAGBotError(f"Store initialization failed: {e}")

        query_info = f" with query: {query}" if query else ""
        console.print(
            f"\n[bold cyan]Fetching up to {max_emails} emails from Gmail{query_info}...[/bold cyan]\n"
        )
        logger.info(f"Fetching up to {max_emails} emails from Gmail...")

        with Spinner("Fetching emails from Gmail..."):
            try:
                emails = self.gmail_client.fetch_emails(
                    max_results=max_emails, query=query
                )
            except GmailClientError as e:
                print_error(f"Failed to fetch emails: {e}")
                raise GmailRAGBotError(f"Failed to fetch emails: {e}")
            except Exception as e:
                print_error(f"Unexpected error fetching emails: {e}")
                raise GmailRAGBotError(f"Unexpected error fetching emails: {e}")

        if not emails:
            print_warning("No emails found.")
            logger.info("No emails found.")
            return

        if len(emails) == 0:
            print_warning("No emails to process.")
            logger.info("No emails to process.")
            return

        print_success(f"Found {len(emails)} emails")
        logger.info(f"Found {len(emails)} emails. Processing...")

        tmp_path = None
        try:
            with Spinner("Processing emails..."):
                with tempfile.NamedTemporaryFile(
                    mode="w", suffix=".txt", delete=False, encoding="utf-8"
                ) as tmp:
                    tmp_path = tmp.name
                    written_count = 0

                    for i, email in enumerate(emails, 1):
                        if not isinstance(email, dict):
                            continue

                        try:
                            subject = email.get("subject", "No Subject")
                            from_addr = email.get("from", "Unknown")
                            date = email.get("date", "")
                            body = email.get("body", "")

                            if not body and not email.get("snippet"):
                                continue

                            if not body:
                                body = email.get("snippet", "")

                            tmp.write(f"Subject: {subject}\n")
                            tmp.write(f"From: {from_addr}\n")
                            tmp.write(f"Date: {date}\n")
                            tmp.write("---\n")
                            tmp.write(f"{body}\n")
                            tmp.write(f"\n{'='*80}\n\n")
                            written_count += 1
                        except (UnicodeEncodeError, OSError) as e:
                            logger.warning(
                                f"Could not write email {email.get('id', 'unknown')}: {e}"
                            )
                            continue

                    if written_count == 0:
                        print_warning("No valid emails to upload")
                        logger.warning("No valid emails to upload")
                        return

                    tmp.flush()
                    os.fsync(tmp.fileno())

            file_size = os.path.getsize(tmp_path)
            if file_size == 0:
                print_warning("Empty file, skipping upload")
                logger.warning("Empty file, skipping upload")
                return

            console.print(
                f"\n[bold yellow]Uploading {file_size / 1024:.2f} KB to file search store...[/bold yellow]\n"
            )
            logger.info(f"Uploading {file_size / 1024:.2f} KB to file search store...")

            with Spinner(
                "Uploading and indexing emails (this may take a few minutes)..."
            ):
                try:
                    self.file_search_manager.upload_file(
                        tmp_path, display_name="gmail-emails"
                    )
                    print_success(f"Successfully indexed {written_count} emails!")
                    logger.info("Emails successfully indexed!")
                except FileSearchError as e:
                    print_error(f"Upload failed: {e}")
                    raise GmailRAGBotError(f"Upload failed: {e}")
                except Exception as e:
                    print_error(f"Unexpected error during upload: {e}")
                    raise GmailRAGBotError(f"Unexpected error during upload: {e}")

        except OSError as e:
            raise GmailRAGBotError(f"Failed to create temporary file: {e}")
        except Exception as e:
            raise GmailRAGBotError(f"Unexpected error processing emails: {e}")
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.unlink(tmp_path)
                except OSError as e:
                    logger.warning(f"Could not delete temporary file: {e}")

    def ask(self, question: str, model: str = "gemini-2.5-flash") -> str:
        if not self.store_initialized:
            raise ValueError("Store not initialized. Call sync_emails() first.")

        if not question or not question.strip():
            raise ValueError("Question cannot be empty")

        # Debug: Show store info
        store_info = self.file_search_manager.get_store_info()
        logger.info(f"Querying store: {store_info.get('name', 'Unknown')}")
        console.print(f"\n[bold cyan]Question:[/bold cyan] {question}\n")
        logger.info(f"Querying: {question}")

        with Spinner(f"Querying with {model}..."):
            try:
                response = self.file_search_manager.query(question, model)
                return response
            except FileSearchError as e:
                print_error(f"Query failed: {e}")
                raise GmailRAGBotError(f"Query failed: {e}")
            except Exception as e:
                print_error(f"Unexpected error during query: {e}")
                raise GmailRAGBotError(f"Unexpected error during query: {e}")

    def list_stores(self):
        try:
            stores = self.file_search_manager.list_stores()
            if not stores:
                console.print("[yellow]No file search stores found.[/yellow]")
                return

            console.print(
                f"\n[bold cyan]Found {len(stores)} file search stores:[/bold cyan]\n"
            )
            for store in stores:
                store_name = getattr(store, "name", "Unknown")
                display_name = getattr(store, "display_name", "N/A")
                console.print(f"  • [green]{store_name}[/green]")
                console.print(f"    Display: {display_name}\n")
                logger.info(f"Store: {store_name} (Display: {display_name})")
        except Exception as e:
            print_error(f"Error listing stores: {e}")
            logger.error(f"Error listing stores: {e}")
