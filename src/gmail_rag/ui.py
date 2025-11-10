"""UI utilities for better terminal feedback"""

from halo import Halo
from rich.console import Console
from rich.panel import Panel

console = Console()


class Spinner:
    """Context manager for spinners"""

    def __init__(self, text: str, spinner: str = "dots"):
        self.text = text
        self.spinner_obj = Halo(text=text, spinner=spinner)

    def __enter__(self):
        self.spinner_obj.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type is None:
            self.spinner_obj.succeed()
        else:
            self.spinner_obj.fail()
        return False

    def update(self, text: str):
        """Update spinner text"""
        self.spinner_obj.text = text


def print_success(message: str):
    """Print success message"""
    console.print(f"[green]✓[/green] {message}")


def print_error(message: str):
    """Print error message"""
    console.print(f"[red]✗[/red] {message}")


def print_warning(message: str):
    """Print warning message"""
    console.print(f"[yellow]⚠[/yellow] {message}")


def print_info(message: str):
    """Print info message"""
    console.print(f"[blue]ℹ[/blue] {message}")


def print_panel(title: str, content: str, style: str = "blue"):
    """Print a panel with title and content"""
    console.print(Panel(content, title=title, border_style=style))


def print_response(response: str):
    """Print AI response in a nice format"""
    panel = Panel(
        response,
        title="[bold cyan]AI Response[/bold cyan]",
        border_style="cyan",
        padding=(1, 2),
    )
    console.print(panel)

