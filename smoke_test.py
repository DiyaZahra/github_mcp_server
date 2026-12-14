import asyncio
import server


async def main():
    print("1. Testing list_repositories...")
    repos = await server.list_repositories(limit=5)
    print("Found repos:", [r["full_name"] for r in repos.get("repositories", [])])

    if repos.get("repositories"):
        first_repo = repos["repositories"][0]["name"]
        print(f"\n2. Testing list_open_issues on '{first_repo}'...")
        issues = await server.list_open_issues(repo=first_repo, limit=5)
        print("Open issues count:", issues.get("open_issues_count"))
        print("Issues:", issues.get("issues"))


if __name__ == "__main__":
    asyncio.run(main())