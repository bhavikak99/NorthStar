"""Spot greetings, "who are you" and "thanks" so an agent can answer in a few lines
instead of running its full pipeline. Only for humans typing; JSON from agents never gets here."""

import re

from common.chat import strip_mentions

_GREETING = re.compile(
    r"^\s*(hi+|hello+|hey+|yo|hiya|howdy|good (morning|afternoon|evening)|namaste|hola|sup|what'?s up|help|start)\W*$"
    r"|who are you|what are you|what can you do|what do you do|what (were|are) you (made|built|for)"
    r"|how can you help|tell me about yourself", re.I)
_THANKS = re.compile(r"^\s*(thanks?( you)?|thx|ty|thank u|great|cool|ok(ay)?|awesome)\W*$", re.I)

THANKS = "You're welcome! 🎄 Ask me anytime, and safe travels."


def smalltalk_reply(text: str, intro: str) -> str | None:
    """Returns the agent's intro for greetings, a short thanks reply, or None for real questions."""
    text = strip_mentions(text)
    if _THANKS.search(text):
        return THANKS
    if _GREETING.search(text):
        return intro
    return None
