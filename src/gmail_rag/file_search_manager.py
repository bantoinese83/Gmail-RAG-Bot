import os
import time
from typing import Optional, List
from google import genai
from google.genai import types
import requests
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
)
from gmail_rag.config import Config
from gmail_rag.logger import get_logger

logger = get_logger(__name__)


class FileSearchError(Exception):
    """Base exception for File Search errors"""


class FileSearchManager:
    def __init__(self, api_key: str):
        if not api_key or not api_key.strip():
            raise ValueError("API key is required")

        try:
            self.client = genai.Client(api_key=api_key)
            logger.info("Gemini client initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize Gemini client: {e}")
            raise FileSearchError(f"Failed to initialize Gemini client: {e}") from e

        self.file_search_store = None

    def create_store(self, display_name: str = "gmail-rag-store") -> str:
        if not display_name or not display_name.strip():
            display_name = "gmail-rag-store"

        try:
            logger.info(f"Creating file search store: {display_name}")
            self.file_search_store = self.client.file_search_stores.create(
                config={"display_name": display_name}
            )
            if not self.file_search_store or not self.file_search_store.name:
                raise FileSearchError("Failed to create file search store")
            logger.info(f"Store created: {self.file_search_store.name}")
            return self.file_search_store.name
        except Exception as e:
            if "already exists" in str(e).lower() or "duplicate" in str(e).lower():
                logger.warning(f"Store with name '{display_name}' already exists")
                raise FileSearchError(
                    f"Store with name '{display_name}' already exists"
                ) from e
            logger.error(f"Failed to create file search store: {e}")
            raise FileSearchError(f"Failed to create file search store: {e}") from e

    def get_or_create_store(
        self, store_name: Optional[str] = None, display_name: str = "gmail-rag-store"
    ) -> str:
        # First, try to list existing stores and use the first one with matching display name
        if not store_name:
            try:
                stores = list(self.client.file_search_stores.list())
                for store in stores:
                    if (
                        hasattr(store, "display_name")
                        and store.display_name == display_name
                    ):
                        logger.info(
                            f"Found existing store: {store.name} (display: {display_name})"
                        )
                        self.file_search_store = store
                        return store.name
            except Exception as e:
                logger.debug(f"Could not list stores: {e}")

        if store_name:
            try:
                if not store_name.startswith("fileSearchStores/"):
                    store_name = f"fileSearchStores/{store_name}"

                logger.info(f"Retrieving existing store: {store_name}")
                self.file_search_store = self.client.file_search_stores.get(
                    name=store_name
                )
                if not self.file_search_store:
                    raise FileSearchError(f"Store {store_name} not found")
                logger.info(f"Store retrieved: {self.file_search_store.name}")
                return self.file_search_store.name
            except Exception as e:
                if "not found" in str(e).lower() or "404" in str(e).lower():
                    logger.info(f"Store {store_name} not found, creating new one...")
                else:
                    logger.warning(f"Could not get store {store_name}: {e}")

        logger.info(f"Creating new store with display name: {display_name}")
        return self.create_store(display_name)

    def list_stores(self) -> List[types.FileSearchStore]:
        """List all file search stores"""
        try:
            stores = list(self.client.file_search_stores.list())
            return stores if stores else []
        except Exception as e:
            logger.error(f"Error listing stores: {e}")
            return []

    def get_store_info(self) -> dict:
        """Get information about the current store"""
        if not self.file_search_store:
            return {"name": "Unknown", "display_name": "N/A"}
        return {
            "name": getattr(self.file_search_store, "name", "Unknown"),
            "display_name": getattr(self.file_search_store, "display_name", "N/A"),
        }

    def upload_file(self, file_path: str, display_name: Optional[str] = None) -> str:
        if not self.file_search_store:
            raise ValueError(
                "File search store not initialized. Call create_store() first."
            )

        if not file_path or not os.path.exists(file_path):
            raise FileNotFoundError(f"File not found: {file_path}")

        file_size = os.path.getsize(file_path)
        if file_size == 0:
            raise ValueError("Cannot upload empty file")

        if file_size > Config.MAX_FILE_SIZE:
            raise FileSearchError(
                f"File size ({file_size / 1024 / 1024:.2f}MB) exceeds maximum "
                f"({Config.MAX_FILE_SIZE / 1024 / 1024}MB)"
            )

        logger.info(f"Uploading file: {file_path} ({file_size / 1024:.2f} KB)")

        if not display_name:
            display_name = os.path.basename(file_path) or "gmail-emails"

        try:
            operation = self.client.file_search_stores.upload_to_file_search_store(
                file=file_path,
                file_search_store_name=self.file_search_store.name,
                config={
                    "display_name": display_name,
                    "chunking_config": {
                        "white_space_config": {
                            "max_tokens_per_chunk": Config.CHUNK_MAX_TOKENS,
                            "max_overlap_tokens": Config.CHUNK_OVERLAP_TOKENS,
                        }
                    },
                },
            )

            if not operation:
                raise FileSearchError("Upload operation failed to start")

            start_time = time.time()
            check_count = 0
            while not operation.done:
                elapsed = time.time() - start_time
                if elapsed > Config.OPERATION_TIMEOUT:
                    raise FileSearchError(
                        f"Upload operation timed out after {Config.OPERATION_TIMEOUT} seconds"
                    )

                time.sleep(Config.OPERATION_CHECK_INTERVAL)
                check_count += 1
                if check_count % 6 == 0:  # Log every 30 seconds
                    logger.debug(f"Upload in progress... ({elapsed:.0f}s elapsed)")

                try:
                    operation = self.client.operations.get(operation)
                except Exception as e:
                    logger.error(f"Failed to check operation status: {e}")
                    raise FileSearchError(
                        f"Failed to check operation status: {e}"
                    ) from e

            if operation.error:
                error_msg = str(operation.error)
                logger.error(f"Upload operation failed: {error_msg}")
                raise FileSearchError(f"Upload failed: {error_msg}")

            logger.info("File uploaded and indexed successfully")

            return self.file_search_store.name

        except FileSearchError:
            raise
        except requests.exceptions.RequestException as e:
            raise FileSearchError(f"Network error during upload: {e}")
        except Exception as e:
            raise FileSearchError(f"Unexpected error during upload: {e}")

    def query(self, question: str, model: str = "gemini-2.5-flash") -> str:
        if not self.file_search_store:
            raise ValueError("File search store not initialized.")

        if not question or not question.strip():
            raise ValueError("Question cannot be empty")

        if len(question) > Config.MAX_QUESTION_LENGTH:
            raise ValueError(
                f"Question too long (max {Config.MAX_QUESTION_LENGTH} characters)"
            )

        valid_models = ["gemini-2.5-flash", "gemini-2.5-pro"]
        if model not in valid_models:
            raise ValueError(f"Invalid model. Must be one of: {valid_models}")

        logger.info(f"Querying with model: {model} (question length: {len(question)})")

        @retry(
            stop=stop_after_attempt(Config.MAX_RETRIES),
            wait=wait_exponential(
                multiplier=Config.RETRY_DELAY, max=Config.RETRY_MAX_DELAY
            ),
            retry=retry_if_exception_type(requests.exceptions.RequestException),
            reraise=True,
        )
        def _execute_query():
            try:
                # Add context to help the model understand it should use the file search
                enhanced_question = (
                    f"You have access to my Gmail emails that have been indexed in a file search store. "
                    f"{question} "
                    "Please search through the indexed emails using the file search tool and provide a detailed answer based on what you find."
                )

                logger.debug(f"Store name: {self.file_search_store.name}")
                logger.debug(f"Original question: {question}")
                logger.debug(f"Enhanced question: {enhanced_question}")

                response = self.client.models.generate_content(
                    model=model,
                    contents=enhanced_question,
                    config=types.GenerateContentConfig(
                        tools=[
                            types.Tool(
                                file_search=types.FileSearch(
                                    file_search_store_names=[
                                        self.file_search_store.name
                                    ]
                                )
                            )
                        ]
                    ),
                )

                if not response:
                    raise FileSearchError("Empty response from model")

                if not hasattr(response, "text") or not response.text:
                    raise FileSearchError("No text in response")

                return response.text.strip()

            except requests.exceptions.RequestException as e:
                logger.warning(f"Network error during query: {e}")
                raise
            except Exception as e:
                error_msg = str(e)
                if "quota" in error_msg.lower() or "rate limit" in error_msg.lower():
                    logger.error("API quota exceeded")
                    raise FileSearchError(
                        "API quota exceeded. Please try again later."
                    ) from e
                elif "invalid" in error_msg.lower() and "api key" in error_msg.lower():
                    logger.error("Invalid API key")
                    raise FileSearchError("Invalid API key") from e
                logger.error(f"Query failed: {e}")
                raise FileSearchError(f"Query failed: {e}") from e

        try:
            result = _execute_query()
            logger.info(
                f"Query completed successfully (response length: {len(result)})"
            )
            return result
        except requests.exceptions.RequestException as e:
            logger.error(f"Network error after {Config.MAX_RETRIES} attempts: {e}")
            raise FileSearchError(
                f"Network error after {Config.MAX_RETRIES} attempts: {e}"
            ) from e

    def query_with_metadata(
        self,
        question: str,
        metadata_filter: Optional[str] = None,
        model: str = "gemini-2.5-flash",
    ) -> str:
        if not self.file_search_store:
            raise ValueError("File search store not initialized.")

        if not question or not question.strip():
            raise ValueError("Question cannot be empty")

        if len(question) > Config.MAX_QUESTION_LENGTH:
            raise ValueError(
                f"Question too long (max {Config.MAX_QUESTION_LENGTH} characters)"
            )

        valid_models = ["gemini-2.5-flash", "gemini-2.5-pro"]
        if model not in valid_models:
            raise ValueError(f"Invalid model. Must be one of: {valid_models}")

        file_search_config = types.FileSearch(
            file_search_store_names=[self.file_search_store.name]
        )

        if metadata_filter:
            if not isinstance(metadata_filter, str) or not metadata_filter.strip():
                raise ValueError("metadata_filter must be a non-empty string")
            file_search_config.metadata_filter = metadata_filter

        logger.info(
            f"Querying with model: {model} and metadata filter: {metadata_filter} "
            f"(question length: {len(question)})"
        )

        @retry(
            stop=stop_after_attempt(Config.MAX_RETRIES),
            wait=wait_exponential(
                multiplier=Config.RETRY_DELAY, max=Config.RETRY_MAX_DELAY
            ),
            retry=retry_if_exception_type(requests.exceptions.RequestException),
            reraise=True,
        )
        def _execute_query():
            try:
                response = self.client.models.generate_content(
                    model=model,
                    contents=question,
                    config=types.GenerateContentConfig(
                        tools=[types.Tool(file_search=file_search_config)]
                    ),
                )

                if not response:
                    raise FileSearchError("Empty response from model")

                if not hasattr(response, "text") or not response.text:
                    raise FileSearchError("No text in response")

                return response.text.strip()

            except requests.exceptions.RequestException as e:
                logger.warning(f"Network error during query: {e}")
                raise
            except Exception as e:
                error_msg = str(e)
                if "quota" in error_msg.lower() or "rate limit" in error_msg.lower():
                    logger.error("API quota exceeded")
                    raise FileSearchError(
                        "API quota exceeded. Please try again later."
                    ) from e
                logger.error(f"Query failed: {e}")
                raise FileSearchError(f"Query failed: {e}") from e

        try:
            result = _execute_query()
            logger.info(
                f"Query completed successfully (response length: {len(result)})"
            )
            return result
        except requests.exceptions.RequestException as e:
            logger.error(f"Network error after {Config.MAX_RETRIES} attempts: {e}")
            raise FileSearchError(
                f"Network error after {Config.MAX_RETRIES} attempts: {e}"
            ) from e

    def delete_store(self, store_name: Optional[str] = None, force: bool = True):
        target_store = store_name or (
            self.file_search_store.name if self.file_search_store else None
        )
        if not target_store:
            raise ValueError("No store specified or initialized.")

        if not target_store.startswith("fileSearchStores/"):
            target_store = f"fileSearchStores/{target_store}"

        try:
            self.client.file_search_stores.delete(
                name=target_store, config={"force": force}
            )
            if self.file_search_store and self.file_search_store.name == target_store:
                self.file_search_store = None
        except Exception as e:
            error_msg = str(e)
            if "not found" in error_msg.lower():
                raise FileSearchError(f"Store {target_store} not found")
            raise FileSearchError(f"Failed to delete store: {e}")
