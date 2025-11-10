import os
import base64
import binascii
import time
from typing import List, Dict, Optional
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
import requests
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
)
from gmail_rag.config import Config
from gmail_rag.logger import get_logger

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
logger = get_logger(__name__)


class GmailClientError(Exception):
    """Base exception for Gmail client errors"""


class GmailClient:
    def __init__(
        self,
        credentials_path: Optional[str] = None,
        token_path: Optional[str] = None,
    ):
        self.credentials_path = credentials_path or Config.GMAIL_CREDENTIALS_PATH
        self.token_path = token_path or Config.GMAIL_TOKEN_PATH
        self.service = None
        self._authenticate()

    def _authenticate(self):
        creds = None
        if os.path.exists(self.token_path):
            try:
                creds = Credentials.from_authorized_user_file(self.token_path, SCOPES)
                logger.debug(f"Loaded credentials from {self.token_path}")
            except (ValueError, OSError) as e:
                logger.warning(f"Could not load token file: {e}")

        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                try:
                    logger.info("Refreshing expired token...")
                    creds.refresh(Request())
                    logger.info("Token refreshed successfully")
                except Exception as e:
                    logger.warning(f"Token refresh failed: {e}. Re-authenticating...")
                    creds = None

            if not creds:
                if not os.path.exists(self.credentials_path):
                    raise FileNotFoundError(
                        f"Credentials file not found: {self.credentials_path}. "
                        "Download from Google Cloud Console."
                    )
                try:
                    logger.info("Starting OAuth flow...")
                    flow = InstalledAppFlow.from_client_secrets_file(
                        self.credentials_path, SCOPES
                    )
                    creds = flow.run_local_server(port=0)
                    logger.info("OAuth authentication successful")
                except Exception as e:
                    logger.error(f"Authentication failed: {e}")
                    raise GmailClientError(f"Authentication failed: {e}") from e

            try:
                with open(self.token_path, "w", encoding="utf-8") as token:
                    token.write(creds.to_json())
                # Set restrictive permissions on token file (read/write for owner only)
                os.chmod(self.token_path, 0o600)
                logger.debug(f"Saved credentials to {self.token_path}")
            except OSError as e:
                logger.warning(f"Could not save token: {e}")

        try:
            self.service = build("gmail", "v1", credentials=creds)
            logger.info("Gmail service initialized successfully")
        except Exception as e:
            logger.error(f"Failed to build Gmail service: {e}")
            raise GmailClientError(f"Failed to build Gmail service: {e}") from e

    def fetch_emails(
        self, max_results: int = 100, query: Optional[str] = None
    ) -> List[Dict]:
        if max_results <= 0:
            raise ValueError("max_results must be positive")
        if max_results > Config.MAX_EMAILS_TOTAL:
            logger.warning(
                f"max_results capped at {Config.MAX_EMAILS_TOTAL} (requested {max_results})"
            )
            max_results = Config.MAX_EMAILS_TOTAL

        query_str = query or ""
        email_data = []
        page_token = None
        fetched = 0

        logger.info(
            f"Fetching up to {max_results} emails"
            + (f" with query: {query_str}" if query_str else "")
        )

        while fetched < max_results:
            try:
                batch_size = min(max_results - fetched, Config.EMAIL_FETCH_PAGE_SIZE)
                request = (
                    self.service.users()
                    .messages()
                    .list(
                        userId="me",
                        maxResults=batch_size,
                        q=query_str,
                        pageToken=page_token,
                    )
                )

                results = self._execute_with_retry(request)

                if not results:
                    logger.debug("No results returned from API")
                    break

                messages = results.get("messages", [])
                if not messages:
                    logger.debug("No messages in results")
                    break

                logger.debug(f"Processing batch of {len(messages)} messages")

                for msg in messages:
                    if fetched >= max_results:
                        break
                    email = self._get_message_details(msg.get("id"))
                    if email:
                        email_data.append(email)
                        fetched += 1
                        if fetched % 10 == 0:
                            logger.debug(f"Fetched {fetched}/{max_results} emails")

                page_token = results.get("nextPageToken")
                if not page_token:
                    logger.debug("No more pages to fetch")
                    break

            except HttpError as error:
                if error.resp.status == 429:
                    retry_after = int(error.resp.headers.get("Retry-After", 60))
                    logger.warning(f"Rate limited. Waiting {retry_after} seconds...")
                    time.sleep(retry_after)
                    continue
                elif error.resp.status == 401:
                    logger.error("Authentication failed")
                    raise GmailClientError(
                        "Authentication failed. Please re-authenticate."
                    ) from error
                else:
                    logger.error(f"Gmail API error: {error}")
                    break
            except (requests.exceptions.RequestException, Exception) as e:
                logger.error(f"Network error fetching emails: {e}")
                break

        logger.info(f"Successfully fetched {len(email_data)} emails")
        return email_data

    @retry(
        stop=stop_after_attempt(Config.MAX_RETRIES),
        wait=wait_exponential(
            multiplier=Config.RETRY_DELAY, max=Config.RETRY_MAX_DELAY
        ),
        retry=retry_if_exception_type(
            (HttpError, requests.exceptions.RequestException)
        ),
        reraise=True,
    )
    def _execute_with_retry(self, request):
        try:
            return request.execute()
        except HttpError as error:
            if error.resp.status == 429:
                retry_after = int(error.resp.headers.get("Retry-After", 60))
                logger.warning(f"Rate limited. Retrying after {retry_after}s...")
                time.sleep(min(retry_after, Config.RETRY_MAX_DELAY))
            raise
        except requests.exceptions.RequestException as e:
            logger.warning(f"Network error: {e}. Retrying...")
            raise

    def _get_message_details(self, msg_id: str) -> Optional[Dict]:
        if not msg_id:
            return None

        try:
            request = (
                self.service.users()
                .messages()
                .get(userId="me", id=msg_id, format="full")
            )
            msg = self._execute_with_retry(request)

            if not msg or "payload" not in msg:
                logger.warning(f"Invalid message structure for {msg_id}")
                return None

            payload = msg.get("payload", {})
            headers = payload.get("headers", [])

            if not isinstance(headers, list):
                headers = []

            subject = next(
                (h.get("value", "") for h in headers if h.get("name") == "Subject"),
                "No Subject",
            )
            sender = next(
                (h.get("value", "") for h in headers if h.get("name") == "From"),
                "Unknown",
            )
            date = next(
                (h.get("value", "") for h in headers if h.get("name") == "Date"), ""
            )

            body = self._extract_body(payload)

            if not body and not msg.get("snippet"):
                logger.warning(f"Empty email body for {msg_id}")
                body = msg.get("snippet", "")

            return {
                "id": msg_id,
                "subject": subject or "No Subject",
                "from": sender or "Unknown",
                "date": date or "",
                "body": body or "",
                "snippet": msg.get("snippet", ""),
            }
        except HttpError as error:
            if error.resp.status == 404:
                logger.debug(f"Message {msg_id} not found")
            elif error.resp.status == 403:
                logger.warning(f"Access denied for message {msg_id}")
            else:
                logger.error(f"Error fetching message {msg_id}: {error}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error fetching message {msg_id}: {e}")
            return None

    def _extract_body(self, payload: Dict) -> str:
        if not payload:
            return ""

        body = ""
        body_parts = []

        if "parts" in payload:
            parts = payload.get("parts", [])
            if not isinstance(parts, list):
                parts = []

            for part in parts:
                if not isinstance(part, dict):
                    continue

                mime_type = part.get("mimeType", "")
                part_body = part.get("body", {})

                if not isinstance(part_body, dict):
                    continue

                data = part_body.get("data")
                if not data:
                    if "parts" in part:
                        nested_body = self._extract_body(part)
                        if nested_body:
                            body_parts.append(nested_body)
                    continue

                try:
                    decoded = base64.urlsafe_b64decode(data)
                    if len(decoded) > Config.MAX_EMAIL_SIZE:
                        logger.warning(
                            f"Email part too large ({len(decoded)} bytes), truncating to {Config.MAX_EMAIL_SIZE}"
                        )
                        decoded = decoded[: Config.MAX_EMAIL_SIZE]

                    if mime_type == "text/plain":
                        text = decoded.decode("utf-8", errors="ignore")
                        body_parts.append(text)
                    elif mime_type == "text/html":
                        html_body = decoded.decode("utf-8", errors="ignore")
                        text_body = self._html_to_text(html_body)
                        if text_body:
                            body_parts.append(text_body)
                except (binascii.Error, UnicodeDecodeError) as e:
                    logger.warning(f"Could not decode email part: {e}")
                    continue
        else:
            mime_type = payload.get("mimeType", "")
            body_data = payload.get("body", {})

            if isinstance(body_data, dict):
                data = body_data.get("data")
                if data:
                    try:
                        decoded = base64.urlsafe_b64decode(data)
                        if len(decoded) > Config.MAX_EMAIL_SIZE:
                            logger.warning(
                                f"Email too large ({len(decoded)} bytes), truncating to {Config.MAX_EMAIL_SIZE}"
                            )
                            decoded = decoded[: Config.MAX_EMAIL_SIZE]

                        if mime_type == "text/plain":
                            body = decoded.decode("utf-8", errors="ignore")
                        elif mime_type == "text/html":
                            html_body = decoded.decode("utf-8", errors="ignore")
                            body = self._html_to_text(html_body)
                    except (binascii.Error, UnicodeDecodeError) as e:
                        logger.warning(f"Could not decode email body: {e}")

        if body_parts:
            body = "\n".join(body_parts)

        return body.strip() if body else ""

    def _html_to_text(self, html: str) -> str:
        import re

        text = re.sub(r"<[^>]+>", "", html)
        text = re.sub(r"\s+", " ", text)
        return text.strip()

    def export_emails_to_text(self, emails: List[Dict], output_path: str):
        if not emails:
            raise ValueError("No emails to export")

        if not output_path:
            raise ValueError("Output path is required")

        try:
            os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
        except OSError:
            pass

        try:
            with open(output_path, "w", encoding="utf-8") as f:
                for email in emails:
                    if not isinstance(email, dict):
                        continue

                    subject = email.get("subject", "No Subject")
                    from_addr = email.get("from", "Unknown")
                    date = email.get("date", "")
                    body = email.get("body", "")

                    try:
                        f.write(f"Subject: {subject}\n")
                        f.write(f"From: {from_addr}\n")
                        f.write(f"Date: {date}\n")
                        f.write("---\n")
                        f.write(f"{body}\n")
                        f.write(f"\n{'='*80}\n\n")
                    except (UnicodeEncodeError, OSError) as e:
                        logger.warning(
                            f"Could not write email {email.get('id', 'unknown')}: {e}"
                        )
                        continue
        except OSError as e:
            raise GmailClientError(f"Failed to write export file: {e}")
