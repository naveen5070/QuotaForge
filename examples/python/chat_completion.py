"""Example Python client for QuotaForge OpenAI-compatible gateway."""

import os
import httpx

API_KEY = os.environ["QUOTAFORGE_API_KEY"]
BASE_URL = os.getenv("QUOTAFORGE_BASE_URL", "http://localhost:8000")


def main() -> None:
    response = httpx.post(
        f"{BASE_URL}/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {API_KEY}",
            "Content-Type": "application/json",
        },
        json={
            "model": "demo-chat",
            "messages": [
                {"role": "user", "content": "Explain retrieval augmented generation."}
            ],
            "max_tokens": 200,
            "temperature": 0.7,
        },
        timeout=30.0,
    )
    response.raise_for_status()
    data = response.json()
    print("Reply:", data["choices"][0]["message"]["content"])
    print("QuotaForge Accounting:", data["quotaforge"])


if __name__ == "__main__":
    main()
