"""Rudolph (Rescue): when holiday travel breaks, NorthStar sends Rudolph.

Run: python -m agents.elf   (port 8002, mailbox; ELF_SEED in .env)

JSON in, JSON out (agent-to-agent, contract from the team brief):
  {"action":"disruption","airline":"United","flight":"UA 123","from":"SFO","to":"JFK","connection_flight":"UA 456",
   "problem":"missed connection","landed":"20:15","connection_departs":"20:20","international":false}
  -> {"rights":[...],"rebooking":[...],"claim_draft":"...","next_steps":[...],"disclaimer":"..."}
  {"action":"preflight","date":"2026-12-20","from":"SFO","destination_country":"India","visa":"F-1","returning_to_us":true}
  -> {"checklist":[{"item","why"}],"packing":[...],"warnings":[...]}
Free text from ASI:One ("landed 8:15, connection was 8:20, United at ORD") gets a friendly plain-text answer.
"""
import asyncio
import os
import re
import time
from datetime import date

from uagents import Agent, Context, Protocol
from uagents_core.contrib.protocols.chat import ChatAcknowledgement, ChatMessage, chat_protocol_spec

from common import llm
from common.flights import flights_text, live_flights
from common.chat import get_text, make_ack, make_json_message, make_text_message, parse_json
from common.smalltalk import smalltalk_reply
from knowledge.airports import AIRPORTS, city_index, label
from knowledge.destinations import DEST
from knowledge.intl_rights import assess
from knowledge.preflight import preflight
from knowledge.rescue_rules import (AIRLINE_NAMES, NAME_TO_CODE, claim_email, is_us, next_steps, problem_kind,
                                    rebooking, us_rights)

DISCLAIMER = "Guidance only, not legal advice. You send the claim; check details with the airline."
COUNTRIES = {**{c.lower(): c for c in DEST}, "china": "China", "nigeria": "Nigeria", "kenya": "Kenya",
             "vietnam": "Vietnam", "nepal": "Nepal", "pakistan": "Pakistan", "bangladesh": "Bangladesh",
             "korea": "South Korea", "south korea": "South Korea", "taiwan": "Taiwan", "brazil": "Brazil",
             "mexico": "Mexico", "uk": "United Kingdom", "england": "United Kingdom", "home": None}
TIME = r"(\d{1,2}[:.]\d{2}\s*(?:am|pm)?|\d{1,2}\s*(?:am|pm))"


# ---------------------------------------------------------------- core logic (pure, testable)
def _minutes(t: str | None) -> int | None:
    if not t or not isinstance(t, str):  # the LLM sometimes sends true/false or a number here
        return None
    m = re.match(r"\s*(\d{1,2})(?:[:.](\d{2}))?\s*(am|pm)?", t.lower())
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2) or 0)
    if m.group(3) == "pm" and h < 12:
        h += 12
    if m.group(3) == "am" and h == 12:
        h = 0
    return h * 60 + mi


def gap_minutes(landed: str | None, departs: str | None) -> int | None:
    a, b = _minutes(landed), _minutes(departs)
    if a is None or b is None:
        return None
    g = (b - a) % 1440
    return 0 if g > 720 else g  # departure before landing means already gone


def disruption(req: dict) -> dict:
    airline = req.get("airline")
    kind = problem_kind(req.get("problem", ""))
    frm, to = (req.get("from") or "").upper() or None, (req.get("to") or "").upper() or None
    final = (req.get("final_destination") or "").upper() or None
    intl = bool(req.get("international")) or any(c in AIRPORTS and not is_us(c) for c in (frm, to, final))
    gap = gap_minutes(req.get("landed"), req.get("connection_departs"))
    if kind == "delay" and gap is not None and req.get("connection_flight"):
        kind = "missed_connection"

    rights: list[str] = []
    us_codes = ("UA", "AA", "DL", "AS", "B6", "WN", "NK", "F9", "HA", "G4")
    us_carrier = NAME_TO_CODE.get(airline or "") in us_codes if airline else not intl
    touches_us = any(is_us(c) for c in (frm, to, final)) or not intl or us_carrier
    if touches_us:
        rights += us_rights(kind, airline, intl, us_carrier)
    if intl and to in AIRPORTS and AIRPORTS[to][2] in ("EU", "UK") and final and AIRPORTS.get(final, ("",) * 3)[2] not in ("EU", "UK") \
            and AIRPORTS.get(frm or "", ("",) * 3)[2] not in ("EU", "UK"):
        rights.append(f"EU/UK261 usually don't cover a trip that starts and ends outside Europe, even with a change in "
                      f"{label(to)}. Your rebooking rights come from the airline's own rules.")
    if intl and kind != "bag":
        carrier = NAME_TO_CODE.get(airline or "", (req.get("flight") or "")[:2].upper() or None)
        extra = assess(frm, final or to, carrier, None, req.get("single_ticket", True))
        skip = ("US flights", "Montreal") if touches_us else ()
        rights += [x.replace("**", "") for x in extra if not any(s in x for s in skip)
                   and not ("No EU/UK/US/Canada" in x and touches_us)]
    if not rights:
        rights.append("Check your airline's conditions of carriage for delays. Ask the desk what they offer and get "
                      "it in writing.")

    filled = dict(req, airline=airline, date=req.get("date") or date.today().isoformat())
    return {
        "rights": rights,
        "rebooking": rebooking(kind, airline, to, final),
        "claim_draft": claim_email(filled, kind),
        "next_steps": next_steps(kind, gap),
        "disclaimer": DISCLAIMER,
        "problem_type": kind,
        "minutes_to_connect": gap,
    }


def rebook_route(req: dict, kind: str) -> tuple[str, str] | None:
    """Where the student needs a new flight from and to, or None if a new flight won't help."""
    frm, to = (req.get("from") or "").upper(), (req.get("to") or "").upper()
    final = (req.get("final_destination") or "").upper()
    if kind == "missed_connection" and to and final:
        return to, final          # stuck at the connection airport
    if kind in ("cancellation", "bumped") and frm and (final or to):
        return frm, final or to   # flight from here never left
    return None


async def disruption_live(req: dict, timeout: float = 12) -> dict:
    """disruption() plus live seats on sale today from AIsa's flight search (sponsor), when it helps."""
    res = disruption(req)
    route = rebook_route(req, res["problem_type"])
    if route:
        day = req.get("date") if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(req.get("date") or "")) else None
        options = await live_flights(*route, day, timeout=timeout)
        if options:
            res["live_flights"] = options
    return res


# ---------------------------------------------------------------- free-text understanding
def parse_free_text(text: str) -> dict:
    low = text.lower()
    f: dict = {}
    m = re.search(r"land(?:ed|s|ing)?\s*(?:at\s*)?" + TIME, low)
    rest = low
    if m:
        f["landed"] = m.group(1).strip()
        rest = low[: m.start()] + " | " + low[m.end() :]
    m = re.search(r"(?:connection|connecting|next flight|departs?|departed|leaves?|left|boarding)[^|\d]{0,25}?" + TIME, rest)
    if m:
        f["connection_departs"] = m.group(1).strip()
    if "landed" not in f or "connection_departs" not in f:
        times = re.findall(TIME, low)
        if len(times) >= 2:
            f.setdefault("landed", times[0])
            f.setdefault("connection_departs", times[1])
    for key, name in sorted(AIRLINE_NAMES.items(), key=lambda kv: -len(kv[0])):
        if re.search(r"\b" + re.escape(key) + r"\b", low):
            f["airline"] = name
            break
    fm = re.search(r"\b([A-Z0-9]{2})\s?(\d{1,4})\b", text)
    if fm and fm.group(1) in NAME_TO_CODE.values():
        f["flight"] = f"{fm.group(1)} {fm.group(2)}"
        f.setdefault("airline", next((n for n, c in NAME_TO_CODE.items() if c == fm.group(1)), None))
    if not f.get("airline"):
        cm = re.search(r"\b(" + "|".join(sorted(set(NAME_TO_CODE.values()) - set(AIRPORTS), key=len, reverse=True)) + r")\b", text)
        if cm and cm.group(1) not in ("AI",) or (cm and "air india" in low):
            f["airline"] = next((n for n, c in NAME_TO_CODE.items() if c == cm.group(1)), None)
    places = []
    for m in re.finditer(r"\b[A-Z]{3}\b", text):
        if m.group(0) in AIRPORTS:
            places.append((m.start(), m.group(0)))
    for name, code in city_index().items():
        for m in re.finditer(r"\b" + re.escape(name) + r"\b", low):
            places.append((m.start(), code))
    seen = set()
    for pos, code in sorted(places):
        if code in seen:
            continue
        seen.add(code)
        before = low[max(0, pos - 12) : pos]
        if re.search(r"from\s+$", before):
            f.setdefault("from", code)
        elif re.search(r"(?:to|heading|going)\s+$", before) and "to" in f:
            f.setdefault("final_destination", code)
        elif re.search(r"(?:at|in|to|into)\s+$", before):
            f.setdefault("to", code)
        else:
            f.setdefault("to", code)
    f["problem"] = next((p for p in ("cancel", "bump", "overbook", "bag", "luggage", "missed", "connection", "delay", "late") if p in low), "delay")
    if f["problem"] in ("connection", "missed"):
        f["problem"] = "missed connection"
    foreign_airline = f.get("airline") in NAME_TO_CODE and NAME_TO_CODE[f["airline"]] not in ("UA", "AA", "DL", "AS", "B6", "WN", "NK", "F9", "HA", "G4")
    f["international"] = "international" in low or foreign_airline or any(not is_us(c) for c in (f.get("from"), f.get("to"), f.get("final_destination")) if c)
    return f


def parse_preflight_text(text: str) -> dict:
    low = text.lower()
    req: dict = {"action": "preflight", "visa": "J-1" if re.search(r"\bj-?1\b", low) else "F-1",
                 "opt": bool(re.search(r"\b(stem )?opt\b", low)), "returning_to_us": "not coming back" not in low}
    for name, country in sorted(COUNTRIES.items(), key=lambda kv: -len(kv[0])):
        if country and re.search(r"\b" + re.escape(name) + r"\b", low):
            req["destination_country"] = country
            break
    m = re.search(r"\b(dec(?:ember)?|jan(?:uary)?)\s*(\d{1,2})\b", low)
    if m:
        month = 12 if m.group(1).startswith("dec") else 1
        req["date"] = f"{2026 if month == 12 else 2027}-{month:02d}-{int(m.group(2)):02d}"
    for code in re.findall(r"\b[A-Z]{3}\b", text):
        if code in AIRPORTS:
            req["from"] = code
            break
    return req


def is_preflight(text: str) -> bool:
    low = text.lower()
    disrupt = re.search(r"missed|cancel|delay|late|landed|bump|stuck|stranded|connection", low)
    pre = re.search(r"flying home|fly home|going home|preflight|pre-flight|before (?:i|my) fl|travel signature|i-20|"
                    r"ds-2019|visa|packing|pack|what do i need|documents", low)
    return bool(pre) and not disrupt


async def llm_fill(text: str, facts: dict) -> dict:
    extra = await llm.ask(
        "Extract from this traveller message a JSON object with keys airline (name), flight, from, to (IATA where the "
        "delayed flight landed), final_destination, landed (HH:MM), connection_departs (HH:MM), problem, "
        f"international (bool). Use null when unknown. Message: {text}",
        "You extract flight details.", json_mode=True, fallback={}) or {}
    for k, v in extra.items():
        if v not in (None, "", "null") and not facts.get(k):
            facts[k] = v
    return facts


# ---------------------------------------------------------------- friendly text for humans
def disruption_text(res: dict, facts: dict) -> str:
    gap = res.get("minutes_to_connect")
    head = "🦌 Rudolph here. Your holiday travel broke, so let's fix it."
    if gap is not None and res["problem_type"] == "missed_connection":
        head += f" You had {gap} min to connect, so treat the connection as missed and act now."
    parts = [head,
             "**Do this now**\n" + "\n".join(f"{i}. {x}" for i, x in enumerate(res["rebooking"], 1)),
             *([flights_text(res["live_flights"])] if res.get("live_flights") else []),
             "**Your rights**\n" + "\n".join(f"• {x}" for x in res["rights"]),
             "**Next steps**\n" + "\n".join(f"• {x}" for x in res["next_steps"]),
             "**Claim email (fill in the [brackets] and send it yourself)**\n" + res["claim_draft"],
             f"_{res['disclaimer']}_"]
    if not facts.get("airline"):
        parts.insert(1, "(Tell me your airline and I'll tailor this.)")
    return "\n\n".join(parts)


def preflight_text(res: dict, req: dict) -> str:
    dest = req.get("destination_country") or "home"
    when = f" on {req['date']}" if req.get("date") else ""
    parts = [f"🦌 Rudolph here. Pre-flight check for flying to {dest}{when} and coming back to the US:",
             "**Documents**\n" + "\n".join(f"☐ {c['item']}: {c['why']}" for c in res["checklist"]),
             "**Packing**\n" + "\n".join(f"☐ {p}" for p in res["packing"]),
             "**Heads up**\n" + "\n".join(f"⚠️ {w}" for w in res["warnings"]),
             f"_{res['disclaimer']}_"]
    return "\n\n".join(parts)


# ---------------------------------------------------------------- the agent
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
chat_proto = Protocol(spec=chat_protocol_spec)
_pending: dict[str, tuple[dict, float]] = {}  # one follow-up question per user
_tasks: set = set()


async def answer_human(ctx: Context, user: str, text: str):
    if user in _pending and time.time() - _pending[user][1] < 900:
        facts, _ = _pending.pop(user)
        new = parse_free_text(text)
        facts.update({k: v for k, v in new.items() if v and k not in ("problem", "international")})
        if not facts.get("airline") and text.strip():
            facts["airline"] = text.strip().title()[:40]
        await ctx.send(user, make_text_message(disruption_text(await disruption_live(facts), facts)))
        return
    if is_preflight(text):
        req = parse_preflight_text(text)
        await ctx.send(user, make_text_message(preflight_text(preflight(req), req)))
        return
    facts = await llm_fill(text, parse_free_text(text))
    if not facts.get("airline") and problem_kind(facts.get("problem", "")) != "bag":
        _pending[user] = (facts, time.time())
        gap = gap_minutes(facts.get("landed"), facts.get("connection_departs"))
        hint = f" You've got {gap} min, so start walking to the transfer desk while you answer." if gap is not None else ""
        await ctx.send(user, make_text_message(f"🦌 I'm on it. Which airline are you flying?{hint}", end_session=False))
        return
    await ctx.send(user, make_text_message(disruption_text(await disruption_live(facts), facts)))


RUDOLPH_INTRO = """Hi, I'm Rudolph 🦌 I help international students when holiday travel breaks:
- ✈️ missed connection, cancelled or delayed flight, lost bag: what you can ask the airline for and how to rebook
- ✉️ a ready-to-send claim email (you send it)
- 🧳 a pre-flight check for F-1/J-1 students flying home (passport, I-20 travel signature, visa)

Try: "Landed 8:15, connection was 8:20, United at ORD" or "Flying home to India Dec 20 from SFO, I'm on F-1."
Guidance only, not legal advice."""


@chat_proto.on_message(ChatMessage)
async def on_chat(ctx: Context, sender: str, msg: ChatMessage):
    await ctx.send(sender, make_ack(msg))
    text = get_text(msg)
    req = parse_json(text)
    if req is not None:  # agent-to-agent: JSON only, no prose
        action = req.get("action")
        try:
            res = await disruption_live(req, timeout=8) if action == "disruption" else preflight(req) if action == "preflight" else \
                {"error": "unknown action; use 'disruption' or 'preflight'"}
        except Exception as e:  # never leave a caller hanging
            ctx.logger.exception("elf failed")
            res = {"error": f"elf failed: {e.__class__.__name__}", "disclaimer": DISCLAIMER}
        await ctx.send(sender, make_json_message(res))
        return
    quick = smalltalk_reply(text, RUDOLPH_INTRO) if text else None
    if quick:  # a human said hi / asked what Rudolph does: short intro
        _pending.pop(sender, None)  # a greeting starts fresh: forget any half-finished question
        await ctx.send(sender, make_text_message(quick))
        return
    if text:
        task = asyncio.create_task(answer_human(ctx, sender, text))
        _tasks.add(task)
        task.add_done_callback(_tasks.discard)


@chat_proto.on_message(ChatAcknowledgement)
async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    pass


def build_agent(**overrides) -> Agent:
    options = dict(
        name="rudolph",  # display name only; the address comes from ELF_SEED, so it does not change
        seed=os.getenv("ELF_SEED", "elf-dev-seed-change-me"),
        port=8002,
        mailbox=True,
        readme_path=os.path.join(ROOT, "readmes", "elf.md"),
        description=("Rudolph rescues international students when holiday travel breaks: missed connections, "
                     "cancellations, bumped flights and lost bags (rights, rebooking, claim email), plus a "
                     "pre-flight check for F-1/J-1 students flying home over winter break."),
    )
    options.update(overrides)
    agent = Agent(**options)
    agent.include(chat_proto, publish_manifest=True)
    return agent


if __name__ == "__main__":
    agent = build_agent()
    print(f"Rudolph address: {agent.address}  (paste into .env as RUDOLPH_ADDRESS)")
    agent.run()
