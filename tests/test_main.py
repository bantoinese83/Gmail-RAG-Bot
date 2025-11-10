import argparse
from types import SimpleNamespace

import pytest

from gmail_rag import cli
from gmail_rag import GmailRAGBotError


@pytest.fixture(autouse=True)
def _silence_console(monkeypatch):
    monkeypatch.setattr(cli, "_console_print", lambda *args, **kwargs: None)


def test_validate_args_rejects_non_positive_max_emails():
    args = argparse.Namespace(max_emails=0, ask=None, credentials="creds.json")
    with pytest.raises(SystemExit):
        cli.validate_args(args)


def test_validate_args_rejects_empty_question():
    args = argparse.Namespace(max_emails=10, ask="   ", credentials="creds.json")
    with pytest.raises(SystemExit):
        cli.validate_args(args)


def test_validate_args_requires_existing_credentials(monkeypatch, tmp_path):
    fake_path = tmp_path / "missing.json"
    args = argparse.Namespace(max_emails=10, ask=None, credentials=str(fake_path))
    with pytest.raises(SystemExit):
        cli.validate_args(args)

    credentials = tmp_path / "creds.json"
    credentials.write_text("{}", encoding="utf-8")
    args.credentials = str(credentials)
    # Should not exit now
    cli.validate_args(args)


def test_ensure_requested_action_exits_when_no_action(monkeypatch):
    args = argparse.Namespace(sync=False, ask=None, list_stores=False)

    class DummyParser:
        def __init__(self):
            self.help_called = False

        def print_help(self):
            self.help_called = True

    parser = DummyParser()
    with pytest.raises(SystemExit):
        cli.ensure_requested_action(args, parser)

    assert parser.help_called is True


def test_run_cli_invokes_sync_and_query(monkeypatch):
    args = argparse.Namespace(
        sync=True,
        ask="reminder",
        list_stores=False,
        store_name="store-123",
        credentials="creds.json",
        model="gemini-2.5-flash",
        max_emails=5,
        query=None,
    )

    events = []

    monkeypatch.setattr(cli, "validate_args", lambda a: events.append(("validate", a)))

    stub_bot = SimpleNamespace()

    def fake_init_bot(credentials_path):
        events.append(("init_bot", credentials_path))
        return stub_bot

    monkeypatch.setattr(cli, "init_bot", fake_init_bot)
    monkeypatch.setattr(
        cli, "initialize_store", lambda bot, store: events.append(("store", store))
    )
    monkeypatch.setattr(
        cli, "handle_sync", lambda bot, a: events.append(("sync", a.max_emails))
    )
    monkeypatch.setattr(
        cli, "handle_question", lambda bot, a: events.append(("question", a.ask))
    )

    cli.run_cli(args)

    assert ("validate", args) in events
    assert ("init_bot", "creds.json") in events
    assert ("store", "store-123") in events
    assert ("sync", 5) in events
    assert ("question", "reminder") in events


def test_run_cli_lists_stores_and_exits(monkeypatch):
    args = argparse.Namespace(
        sync=False,
        ask=None,
        list_stores=True,
        store_name=None,
        credentials="creds.json",
        model="gemini",
        max_emails=10,
        query=None,
    )

    monkeypatch.setattr(cli, "validate_args", lambda a: None)

    called = {}

    class StubBot:
        def list_stores(self):
            called["listed"] = True

    monkeypatch.setattr(cli, "init_bot", lambda credentials_path: StubBot())
    monkeypatch.setattr(cli, "initialize_store", lambda *_, **__: called.update(store=True))
    monkeypatch.setattr(cli, "handle_sync", lambda *args, **kwargs: called.update(sync=True))

    cli.run_cli(args)

    assert called.get("listed") is True
    assert "store" not in called
    assert "sync" not in called


def test_handle_sync_success(monkeypatch):
    args = argparse.Namespace(max_emails=3, query="from:alice", store_name="alpha")
    recorded = {}

    class StubBot:
        def sync_emails(self, **kwargs):
            recorded.update(kwargs)

    monkeypatch.setattr(cli, "print_error", lambda message: (_ for _ in ()).throw(AssertionError(message)))

    cli.handle_sync(StubBot(), args)

    assert recorded["max_emails"] == 3
    assert recorded["query"] == "from:alice"
    assert recorded["store_name"] == "alpha"


def test_handle_sync_propagates_failure(monkeypatch):
    args = argparse.Namespace(max_emails=2, query=None, store_name=None)

    class BadBot:
        def sync_emails(self, **kwargs):
            raise GmailRAGBotError("boom")

    errors = {}
    monkeypatch.setattr(cli, "print_error", lambda message: errors.setdefault("message", message))

    with pytest.raises(SystemExit):
        cli.handle_sync(BadBot(), args)

    assert "boom" in errors["message"]


def test_handle_question_prints_response(monkeypatch):
    args = argparse.Namespace(ask="status", model="gemini-2.5-pro")
    printed = {}

    class StubBot:
        def ask(self, question, model):
            assert question == "status"
            assert model == "gemini-2.5-pro"
            return "All clear"

    monkeypatch.setattr(cli, "print_response", lambda response: printed.setdefault("response", response))
    monkeypatch.setattr(cli, "print_warning", lambda message: (_ for _ in ()).throw(AssertionError(message)))

    cli.handle_question(StubBot(), args)

    assert printed["response"] == "All clear"


def test_handle_question_handles_empty_result(monkeypatch):
    args = argparse.Namespace(ask="status", model="gemini-2.5-pro")
    warnings = {}

    class StubBot:
        def ask(self, question, model):
            return ""

    monkeypatch.setattr(cli, "print_response", lambda _: (_ for _ in ()).throw(AssertionError))
    monkeypatch.setattr(cli, "print_warning", lambda message: warnings.setdefault("message", message))

    cli.handle_question(StubBot(), args)

    assert "Empty response" in warnings["message"]


def test_handle_question_exits_on_failure(monkeypatch):
    args = argparse.Namespace(ask="status", model="gemini")

    class BadBot:
        def ask(self, question, model):
            raise GmailRAGBotError("nope")

    captured = {}
    monkeypatch.setattr(cli, "print_error", lambda message: captured.setdefault("message", message))

    with pytest.raises(SystemExit):
        cli.handle_question(BadBot(), args)

    assert "nope" in captured["message"]

