import base64

import pytest

from gmail_rag.gmail_client import GmailClient


def _encode(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode("utf-8")).decode("utf-8")


def test_extract_body_handles_plain_text():
    client = GmailClient.__new__(GmailClient)
    payload = {
        "mimeType": "text/plain",
        "body": {"data": _encode("hello world")},
    }

    assert client._extract_body(payload) == "hello world"


def test_extract_body_converts_html_to_text():
    client = GmailClient.__new__(GmailClient)
    html = "<p>Deadline <strong>tomorrow</strong></p>"
    payload = {
        "mimeType": "text/html",
        "body": {"data": _encode(html)},
    }

    assert client._extract_body(payload) == "Deadline tomorrow"


def test_extract_body_merges_multipart_variants():
    client = GmailClient.__new__(GmailClient)
    payload = {
        "parts": [
            {
                "mimeType": "text/plain",
                "body": {"data": _encode("First line.")},
            },
            {
                "mimeType": "text/html",
                "body": {"data": _encode("<p>Second line</p>")},
            },
        ]
    }

    body = client._extract_body(payload)

    assert "First line." in body
    assert "Second line" in body


def test_extract_body_ignores_corrupt_segments():
    client = GmailClient.__new__(GmailClient)
    payload = {
        "parts": [
            {
                "mimeType": "text/plain",
                "body": {"data": "%%%"},
            },
            {
                "mimeType": "text/plain",
                "body": {"data": _encode("still ok")},
            },
        ]
    }

    body = client._extract_body(payload)

    assert body == "still ok"

