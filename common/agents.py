"""Call another agent and wait for its answer, with backups (failover).

In plain words:
- `AgentCaller.call()` sends a message to one agent address and waits up to
  `timeout` seconds for that agent to reply.
- uAgents is built around "fire a message, a handler runs when a reply comes
  back", not "call and wait". So we keep a waiting slot (an asyncio Future)
  per address. When a ChatMessage arrives from that address, the agent's
  message handler calls `caller.resolve(sender, text)` and the waiting code
  wakes up with the text.
- `call_role()` reads slots.json, tries the starter agent for a role, then
  each backup, and records every step in a trace like
  "translator by Ana timed out after 15.0s -> switched to backup".

Important: uAgents handles one message at a time per agent. So the code that
waits must run in a background task (see northstar.py), otherwise the reply
could never be read while we wait for it.
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from collections import defaultdict, deque
from pathlib import Path

from common.chat import make_json_message, make_text_message, parse_json

DEFAULT_TIMEOUT = float(os.getenv("AGENT_TIMEOUT", "15"))
SLOTS_PATH = Path(os.getenv("SLOTS_FILE") or Path(__file__).resolve().parent.parent / "slots.json")


def load_slots(path: Path = SLOTS_PATH) -> dict:
    """slots.json: {"role": [{"address", "name", "creator"}, ...]}, starter first.

    Entries whose address is empty or still a placeholder are skipped. An
    address can also be given as "env:JINGLE_ADDRESS" to read it from .env
    ("env:A|B" tries A, then B).
    """
    try:
        raw = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        print(f"[slots] could not read {path}: {exc}")
        return {}
    slots = {}
    for role, entries in raw.items():
        if role.startswith("_"):
            continue
        good = []
        for entry in entries:
            addr = entry.get("address", "")
            if addr.startswith("env:"):
                # "env:A|B" reads A, or B if A is empty (e.g. RUDOLPH_ADDRESS, old name ELF_ADDRESS)
                addr = next((os.getenv(n, "") for n in addr[4:].split("|") if os.getenv(n, "")), "")
            if addr.startswith("agent1q") and "..." not in addr:
                creator = entry.get("creator", "")
                if creator.startswith("env:"):  # e.g. the translator's creator, known only after we buy it
                    creator = os.getenv(creator[4:], "") or "marketplace creator"
                good.append({**entry, "address": addr.strip(), "creator": creator})
        slots[role] = good
    return slots


class AgentCaller:
    def __init__(self):
        # address -> queue of Futures waiting for that agent's next reply
        self._waiting: dict[str, deque] = defaultdict(deque)

    def is_waiting_for(self, address: str) -> bool:
        return bool(self._waiting.get(address))

    def resolve(self, sender: str, text: str) -> bool:
        """Called by the message handler. Returns True if someone was waiting."""
        queue = self._waiting.get(sender)
        while queue:
            fut = queue.popleft()
            if not fut.done():
                fut.set_result(text)
                return True
        return False

    async def call(self, ctx, address: str, payload, timeout: float = DEFAULT_TIMEOUT) -> str:
        """Send payload (dict -> JSON text, str -> plain text) and wait for the reply text.

        Raises asyncio.TimeoutError if no reply comes back in time.
        """
        fut = asyncio.get_running_loop().create_future()
        self._waiting[address].append(fut)
        msg = make_json_message(payload) if isinstance(payload, dict) else make_text_message(payload)
        try:
            await ctx.send(address, msg)
            return await asyncio.wait_for(fut, timeout)
        finally:
            queue = self._waiting.get(address)
            if queue and fut in queue:
                queue.remove(fut)

    async def call_role(self, ctx, slots: dict, role: str, payload, trace: list,
                        expect_json: bool = True, timeout: float = DEFAULT_TIMEOUT):
        """Try the starter for `role`, then each backup.

        Returns (reply, entry) where reply is a dict (expect_json) or str, and
        entry is the slots.json entry that answered (for the credits line).
        Returns (None, None) if every agent for the role failed.
        """
        entries = slots.get(role, [])
        if not entries:
            trace.append(f"{role}: no agent configured in slots.json")
            return None, None
        started = time.monotonic()
        for i, entry in enumerate(entries):
            who = f"{entry.get('name', role)} by {entry.get('creator', '?')}"
            t0 = time.monotonic()
            try:
                text = await self.call(ctx, entry["address"], payload, timeout)
            except asyncio.TimeoutError:
                trace.append(f"{who} did not answer in {timeout:.0f}s")
                continue
            except Exception as exc:  # delivery failure etc.
                trace.append(f"{who} failed: {exc}")
                continue
            reply = parse_json(text) if expect_json else text
            if expect_json and reply is None:
                trace.append(f"{who} replied, but not with JSON")
                continue
            took = time.monotonic() - t0
            if i == 0:
                trace.append(f"{who} answered in {took:.1f}s")
            else:
                trace.append(
                    f"switched to backup {who}, answered {time.monotonic() - started:.1f}s after the first try"
                )
            return reply, entry
        trace.append(f"{role}: every agent failed, NorthStar will answer on its own")
        return None, None
