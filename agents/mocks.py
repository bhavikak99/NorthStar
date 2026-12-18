"""Stand-in agents for testing NorthStar before the real ones are ready.

They follow the same JSON contracts as the real Jingle and Rudolph, with a few
hard-coded answers, plus a fake "bought" translator. Used by run_local.py.
Once Jingle, Rudolph and the bought agents are live, NorthStar talks to the real
addresses in slots.json instead and these are not needed.

A mock can be made "dead" (it ignores every message) to show failover:
    python run_local.py --kill translator
"""

from __future__ import annotations

from uagents import Agent, Context, Protocol
from uagents_core.contrib.protocols.chat import ChatAcknowledgement, ChatMessage, chat_protocol_spec

from common.chat import get_text, make_ack, make_json_message, make_text_message, parse_json

MOCK_TIPS = {
    "tj maxx": [
        {"tip": "Staff count the items you take into the fitting room and give you a numbered tag. "
                "It's routine, not suspicion.", "category": "store", "reports": 4},
        {"tip": "Hang up or hand back what you don't want; there's usually a rack outside the fitting room.",
         "category": "store", "reports": 2},
    ],
    "costco": [{"tip": "Someone checks your receipt at the exit. Just show it; everyone does this.",
                "category": "store", "reports": 3}],
    "ord": [{"tip": "At O'Hare, international to domestic means collecting and re-checking your bags after customs.",
             "category": "airport", "reports": 3},
            {"tip": "Customer service desks near the gates have shorter lines than the main counter.",
             "category": "airport", "reports": 2}],
    "jfk": [{"tip": "At JFK, international to domestic means re-checking your bags after customs. "
                    "Leave at least 2 hours.", "category": "airport", "reports": 5}],
    "sfo": [{"tip": "The international terminal has free filtered water stations after security; bring an empty bottle.",
             "category": "airport", "reports": 2}],
}


def _key(place: str) -> str:
    p = place.lower().replace("airport", "").replace("o'hare", "ord").replace("'s", "").strip()
    for key in MOCK_TIPS:
        if key in p or p in key:
            return key
    return p


def jingle_reply(req: dict) -> dict:
    if req.get("action") == "report":
        return {"ok": True, "tip_id": "t99", "place": req.get("place", ""), "category": "store",
                "cleaned_tip": req.get("tip", "").strip().rstrip(".") + "."}
    tips = MOCK_TIPS.get(_key(req.get("place", "")), [])
    if not tips:
        return {"place": req.get("place", ""), "tips": [], "summary": "No student reports yet for this place.",
                "source": "general advice, not student reported"}
    return {"place": req.get("place", ""), "tips": tips,
            "summary": tips[0]["tip"], "source": "reported by students"}


def elf_reply(req: dict) -> dict:
    if req.get("action") == "preflight":
        return {
            "checklist": [
                {"item": "Passport valid for 6+ months", "why": "Needed to re-enter the US"},
                {"item": "I-20 with a travel signature from your DSO, signed within the last 12 months",
                 "why": "Required to return as an F-1 student"},
                {"item": "Valid F-1 visa stamp, or a plan to renew it abroad", "why": "Checked at the border"},
            ],
            "packing": ["Keep documents in your carry-on", "Check the airline's checked bag allowance"],
            "warnings": ["Ask your international office before travel if your visa expires soon"],
        }
    airline = req.get("airline") or "the airline"
    return {
        "rights": [f"Ask {airline} to rebook you on the next available flight at no cost",
                   "If you're stuck overnight because of the airline, ask for a hotel and meal vouchers",
                   "If you choose not to travel, ask for a refund of the unused ticket"],
        "rebooking": ["Use the airline app first; it's often faster than the line",
                      "Ask the gate agent about partner airlines on the same route"],
        "claim_draft": (f"Hello {airline},\n\nMy flight {req.get('flight') or ''} landed at "
                        f"{req.get('landed') or '[time]'} and I missed my connection "
                        f"{req.get('connection_flight') or ''} departing {req.get('connection_departs') or '[time]'}. "
                        "Please rebook me and reimburse reasonable meal and hotel costs.\n\nThank you,\n[Your name]"),
        "next_steps": ["Keep all receipts", "Get the rebooking confirmation in writing"],
        "disclaimer": "guidance only; you send the claim",
    }


def translator_reply(text: str) -> str:
    # Fake translation, so the demo works without a real translator.
    language = "Hindi"
    first = text.split("\n", 1)[0]
    if " to " in first:
        language = first.split(" to ", 1)[1].split(".")[0]
    body = text.split("\n\n", 1)[1] if "\n\n" in text else text
    return f"[{language} translation by mock translator]\n{body}"


def build_mock(name: str, kind: str, dead: bool = False, **agent_kwargs) -> Agent:
    agent = Agent(name=name, seed=f"northstar-mock-{name}-seed", **agent_kwargs)
    proto = Protocol(spec=chat_protocol_spec)

    @proto.on_message(ChatMessage)
    async def on_chat(ctx: Context, sender: str, msg: ChatMessage):
        if dead:
            ctx.logger.info(f"{name} is switched off (failover test): ignoring message")
            return
        await ctx.send(sender, make_ack(msg))
        text = get_text(msg)
        req = parse_json(text)
        if kind == "jingle":
            await ctx.send(sender, make_json_message(jingle_reply(req or {"action": "ask", "place": text})))
        elif kind == "elf":
            await ctx.send(sender, make_json_message(elf_reply(req or {"action": "disruption"})))
        elif kind == "redactor":
            import re as _re
            red = _re.sub(r"\b[A-Z]\d{7}\b", "[PASSPORT]", text)
            await ctx.send(sender, make_text_message(f"Redacted text: {red}\n\nRemoved items:\n- passport number (mock)"))
        elif kind == "kingmaker":
            target = text.replace("Review", "").strip()
            await ctx.send(sender, make_text_message(
                f"Scorecard for {target}\nReplied: yes\nReply time: 2.3s\nQuality: 8/10\nTip: add an example prompt. (mock)"))
        elif kind == "cocoa":
            await ctx.send(sender, make_text_message(
                "Proud of: sharing so others don't stumble.\nGentle nudge: wear a scarf.\nMarshmallows: 5/5\n"
                'Quote: "Kindness is the warmest coat, sweetheart." — Grandma Cocoa (mock)'))
        elif kind == "weather":
            await ctx.send(sender, make_text_message("Chicago: -3°C, light snow, wind 20 km/h. (mock weather)"))
        elif kind == "travel":
            await ctx.send(sender, make_text_message(
                "If you're stuck overnight near O'Hare, the Blue Line runs 24/7 to downtown Chicago. (mock Roamie)"))
        else:
            await ctx.send(sender, make_text_message(translator_reply(text)))

    @proto.on_message(ChatAcknowledgement)
    async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
        pass

    agent.include(proto)
    return agent
