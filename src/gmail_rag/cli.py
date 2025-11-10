#!/usr/bin/env python3
import argparse
import os
import sys
from typing import Any, Optional

from gmail_rag import (
    GmailRAGBot,
    GmailRAGBotError,
    GmailClientError,
    FileSearchError,
    Spinner,
    print_error,
    print_response,
    print_warning,
)
from gmail_rag.ui import console as ui_console


def _console_print(*segments: Any, **style: Any) -> None:
    """PyDev flags rich.Console.print as undefined some days—wrap it and move on."""
    getattr(ui_console, "print")(*segments, **style)


def validate_args(args: argparse.Namespace) -> None:
    """Validate command line arguments"""
    if args.max_emails and args.max_emails <= 0:
        sys.stderr.write("Error: --max-emails must be positive\n")
        sys.exit(1)

    if args.ask and not args.ask.strip():
        sys.stderr.write("Error: --ask cannot be empty\n")
        sys.exit(1)

    if args.credentials and not os.path.exists(args.credentials):
        sys.stderr.write(
            f"Error: Credentials file not found: {args.credentials}\n"
        )
        sys.exit(1)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Gmail RAG Bot - Query your emails using AI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py --sync --max-emails 50
  python main.py --ask "What emails did I get about the project?"
  python main.py --sync --query "from:important@example.com" --max-emails 100
        """,
    )
    parser.add_argument(
        "--sync",
        action="store_true",
        help="Sync emails from Gmail to file search store",
    )
    parser.add_argument(
        "--max-emails",
        type=int,
        default=100,
        help="Maximum number of emails to sync (default: 100, max: 1000)",
    )
    parser.add_argument(
        "--query",
        type=str,
        default=None,
        help='Gmail search query to filter emails (e.g., "from:example@gmail.com")',
    )
    parser.add_argument(
        "--ask", type=str, default=None, help="Ask a question about your emails"
    )
    parser.add_argument(
        "--model",
        type=str,
        default="gemini-2.5-flash",
        choices=["gemini-2.5-flash", "gemini-2.5-pro"],
        help="Model to use for queries (default: gemini-2.5-flash)",
    )
    parser.add_argument(
        "--store-name",
        type=str,
        default=None,
        help="Existing file search store name to use",
    )
    parser.add_argument(
        "--list-stores", action="store_true", help="List all file search stores"
    )
    parser.add_argument(
        "--credentials",
        type=str,
        default="credentials.json",
        help="Path to Gmail API credentials file",
    )
    return parser


def ensure_requested_action(args: argparse.Namespace, parser: argparse.ArgumentParser) -> None:
    if args.sync or args.ask or args.list_stores:
        return

    parser.print_help()
    sys.exit(1)


def init_bot(credentials_path: str) -> GmailRAGBot:
    try:
        return GmailRAGBot(credentials_path=credentials_path)
    except GmailRAGBotError as exc:
        print_error(str(exc))
        sys.exit(1)


def initialize_store(bot: GmailRAGBot, store_name: Optional[str]) -> None:
    try:
        with Spinner("Initializing file search store..."):
            bot.initialize_store(store_name=store_name)
            store_info = bot.file_search_manager.get_store_info()
            # TODO: expose last_sync_at once the backend stops hiding it.
            _console_print(f"[dim]Using store: {store_info.get('name', 'Unknown')}[/dim]\n")
    except GmailRAGBotError as exc:
        print_error(f"Failed to initialize store: {exc}")
        sys.exit(1)


def handle_sync(bot: GmailRAGBot, args: argparse.Namespace) -> None:
    try:
        bot.sync_emails(
            max_emails=args.max_emails,
            query=args.query,
            store_name=args.store_name,
        )
        _console_print("\n[bold green]✓ Sync completed successfully![/bold green]\n")
    except GmailRAGBotError as exc:
        print_error(f"Sync failed: {exc}")
        sys.exit(1)
    except ValueError as exc:
        print_error(f"Invalid argument: {exc}")
        sys.exit(1)


def handle_question(bot: GmailRAGBot, args: argparse.Namespace) -> None:
    try:
        response = bot.ask(args.ask, model=args.model)
    except GmailRAGBotError as exc:
        print_error(f"Query failed: {exc}")
        sys.exit(1)
    except ValueError as exc:
        print_error(f"Invalid argument: {exc}")
        sys.exit(1)

    if response:
        print_response(response)
    else:
        print_warning("Empty response from model")


def run_cli(args: argparse.Namespace) -> None:
    validate_args(args)

    _console_print("\n[bold blue]Gmail RAG Bot[/bold blue]\n")

    bot = init_bot(credentials_path=args.credentials)

    if args.list_stores:
        bot.list_stores()
        return

    initialize_store(bot, args.store_name)

    if args.sync:
        handle_sync(bot, args)

    if args.ask:
        handle_question(bot, args)


def main() -> None:
    parser = build_arg_parser()

    args = parser.parse_args()
    ensure_requested_action(args, parser)

    try:
        run_cli(args)
    except KeyboardInterrupt:
        _console_print("\n[yellow]Interrupted by user.[/yellow]")
        sys.exit(130)
    except GmailRAGBotError as exc:
        print_error(str(exc))
        sys.exit(1)
    except (GmailClientError, FileSearchError) as exc:
        print_error(str(exc))
        sys.exit(1)
    except ValueError as exc:
        print_error(f"Invalid configuration: {exc}")
        sys.exit(1)
    except Exception as exc:
        print_error(f"Unexpected error: {exc}")
        import traceback

        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
