"""ASI:One LLM helper shared by every agent.

In plain words: `ask()` sends a question to the ASI:One AI and gives back its
answer. If the key is missing, the network drops or the AI is slow, it never
crashes the agent: it returns the `fallback` text you passed in (or None),
so the caller can carry on with a simpler, rule-based answer.

ASI:One speaks the same API as OpenAI, so we use the `openai` library and only
change the base URL. Docs:
https://innovationlab.fetch.ai/resources/docs/asione/build/openai-compatibility
"""

from __future__ import annotations

import asyncio
import json
import os
import re

from dotenv import load_dotenv

load_dotenv()

BASE_URL = os.getenv("ASI1_BASE_URL", "https://api.asi1.ai/v1")
MODEL = os.getenv("ASI1_MODEL", "asi1-mini")
TIMEOUT = float(os.getenv("LLM_TIMEOUT", "20"))

_client = None


def _get_client():
    global _client
    key = os.getenv("ASI1_API_KEY")
    if not key:
        return None
    if _client is None:
        from openai import AsyncOpenAI

        _client = AsyncOpenAI(api_key=key, base_url=BASE_URL, timeout=TIMEOUT)
    return _client


def llm_available() -> bool:
    return bool(os.getenv("ASI1_API_KEY"))


def _extract_json(text: str):
    """Pull the first JSON object out of a reply, even if wrapped in ``` fences."""
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.S)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                return None
    return None


async def ask(prompt: str, system: str = "", json_mode: bool = False, fallback=None):
    """Ask the LLM. Returns a string (or a dict when json_mode=True).

    On any failure returns `fallback`.
    """
    client = _get_client()
    if client is None:
        return fallback
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    if json_mode:
        prompt += "\n\nReply with one JSON object only. No prose, no code fences."
    messages.append({"role": "user", "content": prompt})
    try:
        resp = await asyncio.wait_for(
            client.chat.completions.create(model=MODEL, messages=messages, temperature=0.3),
            timeout=TIMEOUT,
        )
        text = resp.choices[0].message.content or ""
    except Exception as exc:  # network down, bad key, timeout...
        print(f"[llm] call failed, using fallback: {exc!r}")
        return fallback
    if json_mode:
        parsed = _extract_json(text)
        return parsed if isinstance(parsed, dict) else fallback
    return text.strip() or fallback


if __name__ == "__main__":
    # Quick check: python -m common.llm
    async def _main():
        if not llm_available():
            print("No ASI1_API_KEY in .env, so ask() will return the fallback.")
        print(await ask("Say hello to an international student in one sentence.", fallback="(fallback used)"))

    asyncio.run(_main())
