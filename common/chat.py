"""Chat Protocol helpers shared by every agent.

In plain words: Fetch.ai agents talk with a standard envelope called the
Agent Chat Protocol. A message (`ChatMessage`) holds a list of content pieces;
we only use `TextContent` (the text) and `EndSessionContent` ("I'm done").
Every received message must be answered with a `ChatAcknowledgement`
("got it"), which is separate from the real reply.

Team rule: if the text is valid JSON, another agent sent it, so reply with
JSON. Otherwise a human typed it in ASI:One, so reply in friendly text.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from uuid import uuid4

from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement,
    ChatMessage,
    EndSessionContent,
    TextContent,
)


def now() -> datetime:
    return datetime.now(timezone.utc)


def make_text_message(text: str, end_session: bool = True) -> ChatMessage:
    content = [TextContent(type="text", text=text)]
    if end_session:
        content.append(EndSessionContent(type="end-session"))
    return ChatMessage(timestamp=now(), msg_id=uuid4(), content=content)


def make_json_message(payload: dict, end_session: bool = True) -> ChatMessage:
    return make_text_message(json.dumps(payload, ensure_ascii=False), end_session)


def make_ack(msg: ChatMessage) -> ChatAcknowledgement:
    return ChatAcknowledgement(timestamp=now(), acknowledged_msg_id=msg.msg_id)


_MENTION = re.compile(r"^(\s*@agent1q[0-9a-z]+[\s,:]*)+")


def strip_mentions(text: str) -> str:
    """ASI:One/Agentverse put "@agent1q..." in front of messages; drop it."""
    return _MENTION.sub("", text or "").strip()


def get_text(msg: ChatMessage) -> str:
    """Join all the text pieces of a ChatMessage (without a leading @agent mention)."""
    parts = [c.text for c in msg.content if isinstance(c, TextContent)]
    return strip_mentions("\n".join(parts))


def parse_json(text: str):
    """Return a dict if the text is a JSON object, else None."""
    text = (text or "").strip()
    if not text.startswith("{"):
        return None
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None
