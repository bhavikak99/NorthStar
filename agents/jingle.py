"""Jingle (Heads Up): unwritten local rules, reported by students.

Run: python -m agents.jingle   (port 8001, mailbox; JINGLE_SEED in .env)

JSON in, JSON out (agent-to-agent, contract from the team brief):
  {"action":"report","place":"TJ Maxx","city":"San Jose","tip":"...","reporter":"optional"}
  -> {"ok":true,"tip_id":"t27","place":"TJ Maxx","category":"store","cleaned_tip":"..."}
  {"action":"ask","place":"JFK airport","question":"connecting international to domestic"}
  -> {"place":"...","tips":[{"tip","category","reports"}],"summary":"...","source":"reported by students"}
Free text from ASI:One ("Going to TJ Maxx tonight, anything I should know?" or
"Tip: at Trader Joe's bags cost money") gets a friendly plain-text answer.
Tips live in data/tips.json. A report about the same place with a similar meaning bumps "reports".
"""
from __future__ import annotations

import asyncio
import difflib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from uagents import Agent, Context, Protocol
from uagents_core.contrib.protocols.chat import ChatAcknowledgement, ChatMessage, chat_protocol_spec

from common import llm
from common.chat import get_text, make_ack, make_json_message, make_text_message, parse_json
from common.smalltalk import smalltalk_reply

ROOT = Path(__file__).resolve().parent.parent
TIPS_PATH = Path(os.getenv("TIPS_FILE") or ROOT / "data" / "tips.json")
CATEGORIES = ["store", "airport", "restaurant", "holiday", "campus", "transit", "other"]

# words people type -> the place name tips are stored under
ALIASES = {
    "TJ Maxx": ["tj maxx", "tjmaxx", "t.j. maxx", "tj max", "marshalls", "ross", "homegoods"],
    "Costco": ["costco"], "Walmart": ["walmart"], "Target": ["target"],
    "CVS": ["cvs", "walgreens", "rite aid", "pharmacy", "drugstore"],
    "Trader Joe's": ["trader joe", "trader joes", "grocery bag", "bags cost"],
    "Self-checkout": ["self-checkout", "self checkout"],
    "Restaurants": ["restaurant", "dinner out", "eating out", "tipping", "tip the", "waiter", "server", "diner", "cafe"],
    "JFK airport": ["jfk", "kennedy airport"],
    "ORD airport": ["ord", "o'hare", "ohare"],
    "SFO airport": ["sfo", "san francisco airport"],
    "Any US airport": ["airport", "tsa", "security line", "customs", "global entry", "flight"],
    "Secret Santa": ["secret santa", "gift exchange", "white elephant"],
    "Host family dinner": ["host family", "thanksgiving dinner", "christmas dinner", "dinner at", "invited to dinner"],
    "Christmas Day": ["christmas day", "dec 25", "december 25", "christmas eve"],
    "Holidays": ["holiday", "christmas", "winter break", "new year"],
    "Campus": ["campus", "dorm", "international office", "dso"],
    "BART": ["bart", "caltrain", "clipper", "muni"],
    "Uber / Lyft": ["uber", "lyft", "rideshare"],
}
CATEGORY_WORDS = {
    "airport": ["airport", "tsa", "flight", "gate", "customs", "terminal", "baggage"],
    "restaurant": ["restaurant", "tip", "waiter", "menu", "dinner", "cafe", "food"],
    "store": ["store", "shop", "mall", "fitting room", "receipt", "checkout", "cashier", "aisle"],
    "holiday": ["christmas", "holiday", "santa", "gift", "new year", "thanksgiving"],
    "campus": ["campus", "dorm", "class", "professor", "library", "university"],
    "transit": ["bus", "train", "bart", "uber", "lyft", "metro", "subway", "caltrain"],
}
GENERAL = "general advice, not student reported"
STUDENTS = "reported by students"


# ---------------------------------------------------------------- tip storage
def load_tips() -> list[dict]:
    try:
        return json.loads(TIPS_PATH.read_text())
    except (OSError, ValueError):
        return []


def save_tips(tips: list[dict]) -> None:
    tmp = TIPS_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(tips, indent=1, ensure_ascii=False))
    tmp.replace(TIPS_PATH)


def _norm(s: str) -> str:
    s = (s or "").lower().replace("’", "'")
    s = re.sub(r"\b(the|store|shop|airport|international)\b", " ", s)
    return re.sub(r"[^a-z0-9' ]+", " ", s).strip()


def match_place(text: str) -> str | None:
    """Most specific known place mentioned in the text ('Any US airport' and 'Holidays' lose to specific ones)."""
    low = " " + (text or "").lower().replace("’", "'") + " "
    hits = []
    for place, words in ALIASES.items():
        for w in words:
            if re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", low):
                hits.append(place)
                break
    specific = [h for h in hits if h not in ("Any US airport", "Holidays", "Restaurants")]
    return (specific or hits or [None])[0]


def guess_category(text: str) -> str:
    low = (text or "").lower()
    place = match_place(low)
    for tip in load_tips():
        if place and tip["place"] == place:
            return tip["category"]
    for cat, words in CATEGORY_WORDS.items():
        if any(w in low for w in words):
            return cat
    return "other"


def tips_for(place: str, question: str = "") -> list[dict]:
    tips = load_tips()
    key = match_place(place) or match_place(question)
    found = [t for t in tips if key and t["place"] == key]
    if not found and place:  # a place someone reported that has no alias yet: whole-word match only
        n = set(_norm(place).split())
        found = [t for t in tips if n and n == set(_norm(t["place"]).split())]
    found.sort(key=lambda t: -t.get("reports", 1))
    extra = []
    if key and key.endswith("airport") and key != "Any US airport":
        extra = [t for t in tips if t["place"] == "Any US airport"]
    if key == "Holidays":
        extra = [t for t in tips if t["category"] == "holiday" and t["place"] != "Holidays"]
    seen, out = set(), []
    for t in found + sorted(extra, key=lambda t: -t.get("reports", 1)):
        if t["id"] not in seen:
            seen.add(t["id"])
            out.append(t)
    return out[:5]


# ---------------------------------------------------------------- actions
STOP = set("a an the and or but to of in on at for with you your they them it is are be was were this that "
           "how many much into from by as so if when i we our my me just do does dont don't get got will can it's tip".split())


def _words(s: str) -> set[str]:
    return {w.rstrip("s") for w in re.findall(r"[a-z']+", s.lower()) if w not in STOP and len(w) > 2}


def similar(a: str, b: str) -> bool:
    wa, wb = _words(a), _words(b)
    overlap = len(wa & wb) / max(1, min(len(wa), len(wb)))
    return overlap >= 0.5 or difflib.SequenceMatcher(None, a.lower(), b.lower()).ratio() > 0.55


def _basic_clean(tip: str) -> str:
    t = re.sub(r"^\s*(tip|heads up|fyi|psa)\s*[:\-–]\s*", "", tip.strip(), flags=re.I)
    t = re.sub(r"\s+", " ", t).strip()
    if t and t[0].islower():
        t = t[0].upper() + t[1:]
    if t and t[-1] not in ".!?":
        t += "."
    return t


async def report(req: dict) -> dict:
    raw = (req.get("tip") or "").strip()
    if not raw:
        return {"ok": False, "error": "tip is empty"}
    place = (req.get("place") or "").strip() or match_place(raw) or ""
    cleaned = await llm.ask(
        "Rewrite this tip from an international student as 1-2 polite, factual sentences for other new students. "
        "Remove names and personal details. Keep the useful detail. Tip: " + raw,
        "You edit short community tips. Reply with the rewritten tip only.", fallback=None)
    cleaned = _basic_clean(cleaned or raw)
    known = match_place(place) if place else None
    place = known or place.title() or "Other"
    category = guess_category(f"{place} {raw}")
    tips = load_tips()
    for t in tips:  # same place + similar meaning -> count another report
        if _norm(t["place"]) == _norm(place) and (similar(t["tip"], cleaned) or similar(t["tip"], raw)):
            t["reports"] = t.get("reports", 1) + 1
            save_tips(tips)
            return {"ok": True, "tip_id": t["id"], "place": t["place"], "category": t["category"],
                    "cleaned_tip": t["tip"], "reports": t["reports"], "duplicate": True}
    new_id = f"t{max([int(t['id'][1:]) for t in tips if t['id'][1:].isdigit()] + [0]) + 1}"
    tips.append({"id": new_id, "place": place, "city": req.get("city", ""), "category": category, "tip": cleaned,
                 "reports": 1, "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                 "source": "student report"})
    save_tips(tips)
    return {"ok": True, "tip_id": new_id, "place": place, "category": category, "cleaned_tip": cleaned,
            "reports": 1, "duplicate": False}


async def ask(req: dict) -> dict:
    place, question = req.get("place", ""), req.get("question", "")
    found = tips_for(place, question)
    if found:
        tips = [{"tip": t["tip"], "category": t["category"], "reports": t.get("reports", 1)} for t in found]
        summary = await llm.ask(
            "Summarize these student tips about " + (place or "this place") + " in 2-3 friendly sentences for a "
            "new international student" + (f" who asked: {question}" if question else "") + ".\n- "
            + "\n- ".join(t["tip"] for t in found),
            "You are Jingle, a warm, concise guide. No made-up facts.", fallback=None)
        return {"place": found[0]["place"] if not place else place, "tips": tips,
                "summary": summary or found[0]["tip"], "source": STUDENTS}
    general = await llm.ask(
        f"A new international student in the US asks about {place or 'this situation'}: {question or 'anything to know?'} "
        "Give a 2-3 sentence heads-up about unwritten local norms. If unsure, say so.",
        "You are Jingle, a warm, concise guide.", fallback=None)
    return {"place": place, "tips": [],
            "summary": general or f"No student tips yet for {place or 'this'}. If you learn something, tell me and "
                                  "I'll warn the next student.",
            "source": GENERAL}


# ---------------------------------------------------------------- free text from humans
REPORT_RE = re.compile(r"^\s*(tip|heads up|fyi|psa|report)\b|\b(pro tip|just learned|found out|they (count|check|ask|charge))\b", re.I)


async def understand(text: str) -> dict:
    guess = await llm.ask(
        "Classify this message from an international student. Return JSON with keys: action ('report' if they are "
        "sharing a tip or experience, 'ask' if they want advice), place (store/airport/restaurant/situation name), "
        f"city, tip (for report), question (for ask). Message: {text}",
        "You route messages for a tips agent.", json_mode=True, fallback=None)
    if isinstance(guess, dict) and guess.get("action") in ("report", "ask"):
        guess.setdefault("tip", text)
        guess.setdefault("question", text)
        return guess
    if REPORT_RE.search(text):
        return {"action": "report", "place": match_place(text) or _place_after_at(text), "tip": text}
    return {"action": "ask", "place": match_place(text) or _place_after_at(text) or "", "question": text}


def _place_after_at(text: str) -> str:
    m = re.search(r"\b(?:at|to|in|before going to)\s+(?:the\s+)?([A-Z][\w'&]*(?:\s+[A-Z][\w'&]*){0,3})", text)
    return m.group(1) if m else ""


def report_text(res: dict) -> str:
    if not res.get("ok"):
        return "🔔 I didn't catch the tip. Try: \"Tip: at Costco they check your receipt at the exit.\""
    if res.get("duplicate"):
        return (f"🔔 Thanks! Other students said the same about {res['place']}, so it now has "
                f"{res['reports']} reports: \"{res['cleaned_tip']}\"")
    return (f"🔔 Thanks! I saved your tip for {res['place']}: \"{res['cleaned_tip']}\" "
            "The next student who asks will get the heads-up.")


def ask_text(res: dict) -> str:
    place = res.get("place") or "that"
    if not res["tips"]:
        return f"🔔 {res['summary']}\n\n_({res['source']})_"
    lines = [f"🔔 Heads up for {place} ({res['source']}):", res["summary"], ""]
    for t in res["tips"]:
        if t["tip"] != res["summary"]:
            n = t.get("reports", 1)
            lines.append(f"• {t['tip']} ({n} student{'s' if n != 1 else ''})")
    lines.append("\nKnow something others should? Tell me: \"Tip: …\"")
    return "\n".join(lines).strip()


# ---------------------------------------------------------------- the agent
chat_proto = Protocol(spec=chat_protocol_spec)
_tasks: set = set()
_lock = asyncio.Lock()


async def handle(ctx: Context, sender: str, text: str):
    req = parse_json(text)
    try:
        if req is not None:  # agent-to-agent: JSON only
            action = req.get("action")
            async with _lock:
                res = await report(req) if action == "report" else await ask(req) if action == "ask" else \
                    {"error": "unknown action; use 'report' or 'ask'"}
            await ctx.send(sender, make_json_message(res))
            return
        intent = await understand(text)
        async with _lock:
            if intent["action"] == "report":
                reply = report_text(await report(intent))
            else:
                reply = ask_text(await ask(intent))
        await ctx.send(sender, make_text_message(reply))
    except Exception as e:  # never leave a caller hanging
        ctx.logger.exception("jingle failed")
        await ctx.send(sender, make_json_message({"error": f"jingle failed: {e.__class__.__name__}"}) if req is not None
                       else make_text_message("🔔 Sorry, something went wrong. Please try again."))


JINGLE_INTRO = """Hi, I'm Jingle 🔔 I warn international students about the unwritten rules nobody tells you, using tips from students who've been there:
- 🛍️ stores (fitting rooms, receipt checks, bags)
- ✈️ airports (re-checking bags, security lines)
- 🎄 holidays (tipping, Secret Santa, host-family dinners)

Ask: "Going to TJ Maxx tonight, anything I should know?"
Or share one: "Tip: at Trader Joe's, bags cost money.\""""


@chat_proto.on_message(ChatMessage)
async def on_chat(ctx: Context, sender: str, msg: ChatMessage):
    await ctx.send(sender, make_ack(msg))
    text = get_text(msg)
    if not text:
        return
    quick = None if parse_json(text) is not None else smalltalk_reply(text, JINGLE_INTRO)
    if quick:  # a human said hi / asked what Jingle does: short intro, no LLM
        await ctx.send(sender, make_text_message(quick))
        return
    task = asyncio.create_task(handle(ctx, sender, text))  # LLM calls must not block the handler
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


@chat_proto.on_message(ChatAcknowledgement)
async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    pass


def build_agent(**overrides) -> Agent:
    options = dict(
        name="jingle",
        seed=os.getenv("JINGLE_SEED", "jingle-dev-seed-change-me"),
        port=8001,
        mailbox=True,
        readme_path=str(ROOT / "readmes" / "jingle.md"),
        description=("Jingle warns international students about unwritten local rules before they get embarrassed "
                     "(stores, airports, tipping, holiday dinners), using tips reported by other students. "
                     "Ask 'what should I know before going to X' or share a tip."),
    )
    options.update(overrides)
    agent = Agent(**options)
    agent.include(chat_proto, publish_manifest=True)
    return agent


if __name__ == "__main__":
    agent = build_agent()
    print(f"Jingle address: {agent.address}  (paste into .env as JINGLE_ADDRESS)")
    agent.run()
