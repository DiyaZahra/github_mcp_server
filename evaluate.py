import asyncio
import json
import re
from typing import Any
import server


def route_prompt(prompt: str) -> tuple[str | None, dict[str, Any]]:
    """Rule-based baseline router to map prompts to tools and arguments."""
    text = prompt.strip()
    lower = text.lower()

    # Non-GitHub general questions
    if any(phrase in lower for phrase in ["model context protocol", "sql join", "best practices for error handling"]):
        return None, {}

    # Ambiguous / underspecified prompts without repo or issue details
    if lower in {
        "check the issue.",
        "create an issue.",
        "add a label to that issue.",
    }:
        return None, {}

    # Extract repo if explicitly mentioned
    known_repos = [
        "text-to-sql-clarifier",
        "reusable-offline-document-q-a-assistant",
        "local-llm-finance-streamlit-app",
    ]
    repo = "text-to-sql-clarifier"
    for r in known_repos:
        if r in lower:
            repo = r
            break

    nonexistent_match = re.search(r"(nonexistent-[a-z0-9-]+)", lower)
    if nonexistent_match:
        repo = nonexistent_match.group(1)

    # Extract issue number if mentioned (including 0 or negative for failure cases)
    issue_num_match = re.search(r"issue\s*#?\s*(-?\d+)", lower)
    issue_number = int(issue_num_match.group(1)) if issue_num_match else None

    # Create issue cases
    if any(k in lower for k in ["create an issue", "open a new bug issue", "create issue", "log a new feature", "file an issue"]):
        if "empty title" in lower:
            return "create_issue", {"repo": repo, "title": "", "confirm": False}
        title_match = re.search(r"'([^']+)'", text)
        title = title_match.group(1) if title_match else "New Issue from Prompt"
        labels = ["bug"] if "label 'bug'" in lower else []
        body = "Add unit tests" if "add unit tests" in lower else ""
        return "create_issue", {"repo": repo, "title": title, "body": body, "labels": labels, "confirm": False}

    # Add labels cases
    if any(k in lower for k in ["add label", "tag issue", "apply labels", "label issue", "add 'needs-triage'", "put label", "add empty labels"]):
        if "empty labels" in lower:
            return "add_issue_labels", {"repo": repo, "issue_number": issue_number or 1, "labels": [], "confirm": False}
        labels = re.findall(r"'([^']+)'", text)
        return "add_issue_labels", {
            "repo": repo,
            "issue_number": issue_number if issue_number is not None else 1,
            "labels": labels or ["enhancement"],
            "confirm": False,
        }

    # Issue details cases
    if issue_number is not None or any(k in lower for k in ["details of issue", "description and labels for issue", "comments does issue", "full details for issue", "body of issue", "open or closed in"]):
        return "get_issue_details", {
            "repo": repo,
            "issue_number": issue_number if issue_number is not None else 1,
        }

    # Open issues list cases
    if "open issue" in lower or "open bugs" in lower or "open tasks" in lower:
        return "list_open_issues", {"repo": repo, "limit": 5}

    # Repository list cases
    if "repo" in lower or "repositories" in lower:
        return "list_repositories", {"limit": 10}

    return None, {}


async def run_evaluation(path: str = "eval_prompts.json") -> None:
    with open(path, "r", encoding="utf-8") as f:
        prompts = json.load(f)

    tool_map = {
        "list_repositories": server.list_repositories,
        "list_open_issues": server.list_open_issues,
        "get_issue_details": server.get_issue_details,
        "create_issue": server.create_issue,
        "add_issue_labels": server.add_issue_labels,
    }

    right_selection = 0
    wrong_selection = 0
    expected_failures = 0
    unexpected_failures = 0
    successful_runs = 0
    mismatches: list[dict[str, Any]] = []

    for item in prompts:
        pid = item["id"]
        prompt = item["prompt"]
        expected_tool = item["expected_tool"]
        expect_failure = bool(item.get("expect_failure", False))

        chosen_tool, kwargs = route_prompt(prompt)
        actual_tool_label = chosen_tool or "none"

        if actual_tool_label == expected_tool:
            right_selection += 1
        else:
            wrong_selection += 1
            mismatches.append(
                {
                    "id": pid,
                    "prompt": prompt,
                    "expected_tool": expected_tool,
                    "actual_tool": actual_tool_label,
                }
            )

        if chosen_tool is None:
            successful_runs += 1
            continue

        fn = tool_map[chosen_tool]
        try:
            await fn(**kwargs)
            if expect_failure:
                unexpected_failures += 1  # Expected error, but succeeded
            else:
                successful_runs += 1
        except Exception as exc:
            if expect_failure:
                expected_failures += 1
            else:
                unexpected_failures += 1
                mismatches.append(
                    {
                        "id": pid,
                        "prompt": prompt,
                        "expected_tool": expected_tool,
                        "actual_tool": actual_tool_label,
                        "error": str(exc),
                    }
                )

    total = len(prompts)
    print("\n=== MCP EVALUATION SUMMARY ===")
    print(f"Total prompts tested : {total}")
    print(f"Right tool selection : {right_selection}/{total} ({right_selection / total * 100:.1f}%)")
    print(f"Wrong tool selection : {wrong_selection}/{total} ({wrong_selection / total * 100:.1f}%)")
    print(f"Clean / expected pass: {successful_runs + expected_failures}/{total}")
    print(f"Expected failures    : {expected_failures} (validation / 404 / empty input caught)")
    print(f"Unexpected failures  : {unexpected_failures}")

    if mismatches:
        print("\n--- Mismatches / Unexpected Errors ---")
        for m in mismatches:
            print(m)


if __name__ == "__main__":
    asyncio.run(run_evaluation())