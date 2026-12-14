import asyncio
import server


async def main():
    result = await server.create_issue(
        repo="text-to-sql-clarifier",
        title="Test guardrail preview",
        body="This should NOT be created on GitHub yet.",
        labels=["test"],
        confirm=False,
    )
    print("Guardrail response:", result)


if __name__ == "__main__":
    asyncio.run(main())