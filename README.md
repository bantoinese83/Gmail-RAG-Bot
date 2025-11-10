# Gmail RAG Bot

> A powerful Retrieval Augmented Generation (RAG) system that indexes your Gmail emails and enables natural language queries using Google's Gemini AI with File Search capabilities.

[![Python 3.8+](https://img.shields.io/badge/python-3.8+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

## Overview

Gmail RAG Bot transforms your Gmail inbox into a searchable knowledge base using Google's Gemini AI. It fetches emails from your Gmail account, indexes them into Gemini's File Search store, and allows you to query your email history using natural language questions.

### Key Features

- 🔍 **Natural Language Queries**: Ask questions about your emails in plain English
- 📧 **Gmail Integration**: Seamless integration with Gmail API for email retrieval
- 🤖 **AI-Powered Search**: Leverages Google Gemini's File Search for intelligent email discovery
- 🔎 **Advanced Filtering**: Support for Gmail search queries to filter emails before indexing
- 📦 **Automatic Chunking**: Smart text chunking with configurable token limits and overlap
- 🚀 **Scalable**: Handles large email volumes with pagination and rate limiting
- 🔒 **Secure**: OAuth 2.0 authentication with token refresh support

## Table of Contents

- [Installation](#installation)
- [Quick Start](#quick-start)
- [Configuration](#configuration)
- [Usage](#usage)
- [Architecture](#architecture)
- [Examples](#examples)
- [Troubleshooting](#troubleshooting)
- [Contributing](#contributing)
- [License](#license)

## Installation

### Prerequisites

- Python 3.8 or higher
- Gmail account with API access
- Google Gemini API key

### Install from Source

1. **Clone the repository**:
   ```bash
   git clone https://github.com/bantoinese83/Gmail-RAG-Bot.git
   cd Gmail-RAG-Bot
   ```

2. **Create and activate a virtual environment**:
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

3. **Install the package**:
   ```bash
   pip install -e .
   ```

   Or install dependencies directly:
   ```bash
   pip install -r requirements.txt
   ```

## Quick Start

### 1. Gmail API Setup

1. Visit the [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project or select an existing one
3. Enable the **Gmail API** for your project
4. Create **OAuth 2.0 credentials** (Desktop application type)
5. Download the credentials JSON file and save it as `credentials.json` in the project root

### 2. Gemini API Key

1. Obtain your API key from [Google AI Studio](https://makersuite.google.com/app/apikey)
2. Create a `.env` file in the project root:
   ```bash
   GEMINI_API_KEY=your_api_key_here
   ```

### 3. First Run

```bash
# Sync your first batch of emails
python main.py --sync --max-emails 50

# Query your emails
python main.py --ask "What are the main topics in my recent emails?"
```

## Configuration

Configuration is managed through environment variables in a `.env` file:

```bash
# Required
GEMINI_API_KEY=your_gemini_api_key

# Optional - Gmail API
GMAIL_CREDENTIALS_PATH=credentials.json
GMAIL_TOKEN_PATH=token.json

# Optional - File Search Store
DEFAULT_STORE_NAME=gmail-rag-store
MAX_FILE_SIZE=104857600  # 100MB in bytes
MAX_EMAIL_SIZE=26214400  # 25MB in bytes

# Optional - Retry Configuration
MAX_RETRIES=3
RETRY_DELAY=2
RETRY_MAX_DELAY=60

# Optional - Email Fetching
MAX_EMAILS_TOTAL=1000
EMAIL_FETCH_PAGE_SIZE=100

# Optional - Chunking
CHUNK_MAX_TOKENS=500
CHUNK_OVERLAP_TOKENS=50

# Optional - Logging
LOG_LEVEL=INFO
LOG_FILE=logs/gmail_rag.log
```

## Usage

### Command-Line Interface

#### Sync Emails

Index emails from your Gmail account:

```bash
# Sync default number of emails (100)
python main.py --sync

# Sync specific number of emails
python main.py --sync --max-emails 200

# Sync with Gmail search filter
python main.py --sync --max-emails 100 --query "from:important@example.com"

# Use specific file search store
python main.py --sync --store-name fileSearchStores/your-store-id
```

#### Query Emails

Ask natural language questions about your indexed emails:

```bash
# Basic query
python main.py --ask "What emails did I receive about the project deadline?"

# Query with specific model
python main.py --ask "Summarize all emails from last week" --model gemini-2.5-pro

# Query after syncing
python main.py --sync --max-emails 50 --ask "What are the main topics?"
```

#### Manage Stores

```bash
# List all file search stores
python main.py --list-stores
```

### Programmatic Usage

```python
from gmail_rag import GmailRAGBot

# Initialize the bot
bot = GmailRAGBot(credentials_path="credentials.json")

# Initialize store
bot.initialize_store(display_name="my-email-store")

# Sync emails
bot.sync_emails(max_emails=100, query="from:important@example.com")

# Query emails
response = bot.ask("What are the main topics in my emails?")
print(response)
```

## Architecture

### Components

- **GmailClient**: Handles Gmail API authentication and email fetching
- **FileSearchManager**: Manages Gemini File Search store operations
- **GmailRAGBot**: Main orchestrator that coordinates email syncing and querying
- **CLI**: Command-line interface for user interactions

### Data Flow

1. **Email Fetching**: Gmail API retrieves emails based on search criteria
2. **Processing**: Emails are formatted and written to a temporary file
3. **Indexing**: File is uploaded to Gemini File Search store with chunking
4. **Querying**: Natural language questions are processed using Gemini with File Search tools

### Security

- OAuth 2.0 authentication with automatic token refresh
- Credentials stored locally (never committed to version control)
- Environment variables for sensitive configuration
- `.gitignore` configured to exclude secrets and tokens

## Examples

### Example 1: Sync Recent Emails

```bash
python main.py --sync --max-emails 50
```

### Example 2: Query Specific Topics

```bash
python main.py --ask "What did John say about the meeting?"
```

### Example 3: Filtered Sync and Query

```bash
python main.py --sync \
  --max-emails 100 \
  --query "subject:project OR from:team@company.com" \
  --ask "What are the action items from the team?"
```

### Example 4: Use Different Model

```bash
python main.py --ask "Analyze sentiment of recent emails" --model gemini-2.5-pro
```

## Troubleshooting

### Common Issues

**Credentials not found**
- Ensure `credentials.json` exists in the project root
- Verify the path in `GMAIL_CREDENTIALS_PATH` environment variable

**API key error**
- Check that `GEMINI_API_KEY` is set in your `.env` file
- Verify the API key is valid and has File Search API access enabled

**No emails found**
- Verify your Gmail search query syntax
- Check that you have emails matching your search criteria
- Ensure Gmail API is properly enabled in Google Cloud Console

**Store not initialized**
- Run `--sync` first before attempting to query
- Check that the file search store was created successfully

**Rate limiting**
- The bot automatically handles rate limits with exponential backoff
- Reduce `--max-emails` if you encounter frequent rate limits

**Authentication errors**
- Delete `token.json` and re-authenticate
- Ensure OAuth consent screen is properly configured in Google Cloud Console

## Contributing

Contributions are welcome! Please follow these guidelines:

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

### Development Setup

```bash
# Install development dependencies
pip install -e ".[dev]"

# Run tests
pytest

# Format code
black src/ tests/

# Lint code
ruff check src/ tests/
```

## License

This project is licensed under the MIT License - see the LICENSE file for details.

## Acknowledgments

- [Google Gemini API](https://ai.google.dev/) for AI capabilities
- [Gmail API](https://developers.google.com/gmail/api) for email access
- Built with Python and modern packaging standards

---

**Note**: This tool requires appropriate API access and may be subject to usage limits and costs associated with Google's APIs. Please review Google's pricing and terms of service.
