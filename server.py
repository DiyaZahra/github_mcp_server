try:
    import pywintypes  # noqa: F401
except ImportError:
    pass

import os
from typing import Any
from dotenv import load_dotenv
import httpx
from mcp.server.mcpserver import MCPServer

load_dotenv()

GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "").strip()
DEFAULT_OWNER = os.getenv("GITHUB_DEFAULT_OWNER", "DiyaZahra").strip()
GITHUB_API_BASE = "https://api.github.com"

mcp = MCPServer("GitHub Issues MCP Server")


def _get_headers() -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if GITHUB_TOKEN:
        headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"
    return headers


def _handle_http_error(response: httpx.Response, path: str) -> None:
    if response.status_code == 401:
        raise ValueError("GitHub token is invalid or expired (401 Unauthorized).")
    if response.status_code == 403:
        raise ValueError("GitHub API rate limit or permission error (403 Forbidden).")
    if response.status_code == 404:
        raise ValueError(f"GitHub resource not found: {path} (404 Not Found).")
    if response.status_code == 422:
        raise ValueError(f"GitHub validation error (422): {response.text}")
    response.raise_for_status()


async def _github_get(path: str, params: dict[str, Any] | None = None) -> dict[str, Any] | list[Any]:
    if not GITHUB_TOKEN:
        raise ValueError("GITHUB_TOKEN is missing. Please check your .env file.")

    url = f"{GITHUB_API_BASE}{path}"
    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.get(url, headers=_get_headers(), params=params)
        _handle_http_error(response, path)
        return response.json()


async def _github_post(path: str, payload: dict[str, Any]) -> dict[str, Any] | list[Any]:
    if not GITHUB_TOKEN:
        raise ValueError("GITHUB_TOKEN is missing. Please check your .env file.")

    url = f"{GITHUB_API_BASE}{path}"
    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.post(url, headers=_get_headers(), json=payload)
        _handle_http_error(response, path)
        return response.json()


@mcp.tool()
async def list_repositories(limit: int = 10) -> dict[str, Any]:
    """[Read-only] Lists GitHub repositories accessible to the authenticated user."""
    safe_limit = max(1, min(limit, 30))
    repos = await _github_get("/user/repos", params={"per_page": safe_limit, "sort": "updated"})
    if not isinstance(repos, list):
        return {"repositories": []}

    formatted = [
        {
            "name": repo.get("name"),
            "full_name": repo.get("full_name"),
            "private": repo.get("private"),
            "open_issues_count": repo.get("open_issues_count"),
            "url": repo.get("html_url"),
        }
        for repo in repos
    ]
    return {"count": len(formatted), "repositories": formatted}


@mcp.tool()
async def list_open_issues(repo: str, owner: str | None = None, limit: int = 10) -> dict[str, Any]:
    """[Read-only] Fetches open issues for a GitHub repository, excluding pull requests."""
    repo_owner = (owner or DEFAULT_OWNER).strip()
    repo_name = repo.strip()
    if not repo_owner or not repo_name:
        raise ValueError("Both owner and repo are required.")

    safe_limit = max(1, min(limit, 30))
    items = await _github_get(
        f"/repos/{repo_owner}/{repo_name}/issues",
        params={"state": "open", "per_page": safe_limit},
    )
    if not isinstance(items, list):
        return {"repository": f"{repo_owner}/{repo_name}", "issues": []}

    issues = []
    for item in items:
        if "pull_request" in item:
            continue
        issues.append(
            {
                "number": item.get("number"),
                "title": item.get("title"),
                "state": item.get("state"),
                "labels": [lbl.get("name") for lbl in item.get("labels", []) if isinstance(lbl, dict)],
                "author": item.get("user", {}).get("login") if isinstance(item.get("user"), dict) else None,
                "url": item.get("html_url"),
            }
        )

    return {
        "repository": f"{repo_owner}/{repo_name}",
        "open_issues_count": len(issues),
        "issues": issues,
    }


@mcp.tool()
async def get_issue_details(repo: str, issue_number: int, owner: str | None = None) -> dict[str, Any]:
    """[Read-only] Retrieves full details (body, state, labels, comments count) for a specific issue."""
    repo_owner = (owner or DEFAULT_OWNER).strip()
    repo_name = repo.strip()
    if not repo_owner or not repo_name:
        raise ValueError("Both owner and repo are required.")
    if issue_number < 1:
        raise ValueError("issue_number must be 1 or greater.")

    issue = await _github_get(f"/repos/{repo_owner}/{repo_name}/issues/{issue_number}")
    if not isinstance(issue, dict):
        raise ValueError("Unexpected issue payload format received from GitHub.")

    return {
        "repository": f"{repo_owner}/{repo_name}",
        "number": issue.get("number"),
        "title": issue.get("title"),
        "state": issue.get("state"),
        "body": issue.get("body") or "",
        "labels": [lbl.get("name") for lbl in issue.get("labels", []) if isinstance(lbl, dict)],
        "comments": issue.get("comments", 0),
        "url": issue.get("html_url"),
    }


@mcp.tool()
async def create_issue(
    repo: str,
    title: str,
    body: str = "",
    labels: list[str] | None = None,
    owner: str | None = None,
    confirm: bool = False,
) -> dict[str, Any]:
    """[Write - Requires Confirmation] Creates a new GitHub issue. Ask the user for confirmation first and pass confirm=True only after explicit approval."""
    repo_owner = (owner or DEFAULT_OWNER).strip()
    repo_name = repo.strip()
    clean_title = title.strip()
    clean_labels = [lbl.strip() for lbl in (labels or []) if lbl.strip()]

    if not repo_owner or not repo_name:
        raise ValueError("Both owner and repo are required.")
    if not clean_title:
        raise ValueError("Issue title cannot be empty.")

    preview = {
        "repository": f"{repo_owner}/{repo_name}",
        "title": clean_title,
        "body": body,
        "labels": clean_labels,
    }

    if not confirm:
        return {
            "status": "confirmation_required",
            "action": "create_issue",
            "message": "Please confirm if you want to create this GitHub issue. Call again with confirm=True after approval.",
            "preview": preview,
        }

    payload: dict[str, Any] = {"title": clean_title}
    if body:
        payload["body"] = body
    if clean_labels:
        payload["labels"] = clean_labels

    created = await _github_post(f"/repos/{repo_owner}/{repo_name}/issues", payload)
    if not isinstance(created, dict):
        raise ValueError("Unexpected response format after creating issue.")

    return {
        "status": "created",
        "repository": f"{repo_owner}/{repo_name}",
        "number": created.get("number"),
        "title": created.get("title"),
        "url": created.get("html_url"),
    }


@mcp.tool()
async def add_issue_labels(
    repo: str,
    issue_number: int,
    labels: list[str],
    owner: str | None = None,
    confirm: bool = False,
) -> dict[str, Any]:
    """[Write - Requires Confirmation] Adds labels to an existing GitHub issue. Ask the user for confirmation first and pass confirm=True only after explicit approval."""
    repo_owner = (owner or DEFAULT_OWNER).strip()
    repo_name = repo.strip()
    clean_labels = [lbl.strip() for lbl in labels if lbl.strip()]

    if not repo_owner or not repo_name:
        raise ValueError("Both owner and repo are required.")
    if issue_number < 1:
        raise ValueError("issue_number must be 1 or greater.")
    if not clean_labels:
        raise ValueError("At least one valid label is required.")

    preview = {
        "repository": f"{repo_owner}/{repo_name}",
        "issue_number": issue_number,
        "labels_to_add": clean_labels,
    }

    if not confirm:
        return {
            "status": "confirmation_required",
            "action": "add_issue_labels",
            "message": f"Please confirm if you want to add labels {clean_labels} to issue #{issue_number}. Call again with confirm=True after approval.",
            "preview": preview,
        }

    updated = await _github_post(
        f"/repos/{repo_owner}/{repo_name}/issues/{issue_number}/labels",
        {"labels": clean_labels},
    )
    applied_labels = [lbl.get("name") for lbl in updated if isinstance(updated, list) and isinstance(lbl, dict)]

    return {
        "status": "labels_added",
        "repository": f"{repo_owner}/{repo_name}",
        "issue_number": issue_number,
        "labels": applied_labels,
    }


if __name__ == "__main__":
    mcp.run()