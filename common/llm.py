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

# Backup provider: AIsa (sponsor, https://aisa.one), one OpenAI-compatible API
# for 100+ models. Used only when ASI:One fails or has no key.
AISA_BASE_URL = os.getenv("AISA_BASE_URL", "https://api.aisa.one/v1")
AISA_MODEL = os.getenv("AISA_MODEL", "gpt-4.1-mini")

# Rudolph's own brain: Runware (sponsor, https://runware.ai), OpenAI-compatible chat API.
# Docs: https://runware.ai/docs/tools/compatible-apis
RUNWARE_BASE_URL = os.getenv("RUNWARE_BASE_URL", "https://api.runware.ai/v1")
RUNWARE_MODEL = os.getenv("RUNWARE_MODEL", "google:gemini@3.1-flash-lite")

_clients: dict = {}


def _client_for(name: str, key_env: str, base_url: str):
    key = os.getenv(key_env)
    if not key:
        return None
    if name not in _clients:
        from openai import AsyncOpenAI

        _clients[name] = AsyncOpenAI(api_key=key, base_url=base_url, timeout=TIMEOUT)
    return _clients[name]


def _providers(prefer: str = ""):
    """(label, client, model) in the order we try them: ASI:One first, AIsa as backup.
    prefer="runware" puts Runware first (Rudolph uses it), with the others as backups."""
    out = []
    runware = _client_for("runware", "RUNWARE_API_KEY", RUNWARE_BASE_URL) if prefer == "runware" else None
    if runware:
        out.append(("Runware", runware, RUNWARE_MODEL))
    asi = _client_for("asi1", "ASI1_API_KEY", BASE_URL)
    if asi:
        out.append(("ASI:One", asi, MODEL))
    aisa = _client_for("aisa", "AISA_API_KEY", AISA_BASE_URL)
    if aisa:
        out.append(("AIsa", aisa, AISA_MODEL))
    return out


def llm_available() -> bool:
    return bool(os.getenv("ASI1_API_KEY") or os.getenv("AISA_API_KEY") or os.getenv("RUNWARE_API_KEY"))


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


async def ask(prompt: str, system: str = "", json_mode: bool = False, fallback=None, prefer: str = ""):
    """Ask the LLM. Returns a string (or a dict when json_mode=True).

    On any failure returns `fallback`.
    """
    providers = _providers(prefer)
    if not providers:
        return fallback
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    if json_mode:
        prompt += "\n\nReply with one JSON object only. No prose, no code fences."
    messages.append({"role": "user", "content": prompt})
    text = None
    for label, client, model in providers:
        try:
            resp = await asyncio.wait_for(
                client.chat.completions.create(model=model, messages=messages, temperature=0.3),
                timeout=TIMEOUT,
            )
            text = resp.choices[0].message.content or ""
            if os.getenv("LLM_LOG"):
                print(f"[llm] answered by {label}")
            break
        except Exception as exc:  # network down, bad key, timeout... try the next provider
            print(f"[llm] {label} call failed: {exc!r}")
    if text is None:
        return fallback
    if json_mode:
        parsed = _extract_json(text)
        return parsed if isinstance(parsed, dict) else fallback
    return text.strip() or fallback


if __name__ == "__main__":
    # Quick check: python -m common.llm
    async def _main():
        if not llm_available():
            print("No ASI1_API_KEY or AISA_API_KEY in .env, so ask() will return the fallback.")
        print(await ask("Say hello to an international student in one sentence.", fallback="(fallback used)"))

    asyncio.run(_main())
