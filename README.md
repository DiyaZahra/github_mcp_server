# GitHub Issues MCP Server

A custom **Model Context Protocol (MCP)** server built in Python that exposes authenticated GitHub repository and issue management tools with read-only defaults, confirmation guardrails for write operations, and a 50-prompt tool-selection evaluation suite.

## Features

- **Authenticated GitHub REST API Integration:** Connects via a Personal Access Token (`GITHUB_TOKEN`) rather than relying on public web search.
- **Read-Only Tools (Safe by Default):**
  - `list_repositories` — Lists accessible repositories with open issue counts.
  - `list_open_issues` — Fetches open issues for a repository (excluding pull requests).
  - `get_issue_details` — Retrieves full issue body, state, labels, and comment counts.
- **Confirmation-Gated Write Tools:**
  - `create_issue` — Requires `confirm=True`; returns a structured preview and confirmation prompt when `confirm=False`.
  - `add_issue_labels` — Requires `confirm=True` before modifying labels on an existing issue.
- **50-Prompt Evaluation & Refinement:** Tracks right tool selection, wrong tool selection, and expected vs. unexpected tool failures across 50 test cases.

## Tech Stack

- **Language:** Python 3.14
- **Protocol & SDK:** Model Context Protocol (`mcp` Python SDK)
- **HTTP Client:** `httpx` (async)
- **Configuration:** `python-dotenv`

## Project Structure

```text
github_mcp_server/
├── server.py            # MCP server with read/write tools, error handling & confirmation guardrails
├── eval_prompts.json    # 50 test prompts (read, write, ambiguous/no-tool, and failure edge cases)
├── evaluate.py          # Automated evaluation script tracking routing accuracy & tool failures
├── smoke_test.py        # Quick live API connectivity check
├── test_guardrail.py    # Verification test for write confirmation guardrail
├── requirements.txt     # Project dependencies
└── README.md            # Project documentation