"""NorthStar: the orchestrator agent students talk to in ASI:One.

What happens when a student writes "Going to TJ Maxx tonight, tell me in Hindi":

1. understand()  - work out the intent (report a tip, ask about a place,
                   travel problem, pre-flight check, general), the place,
                   flight details and the student's language. Uses the
                   ASI:One LLM, with keyword rules as a backup.
2. gather()      - call our helper agents, in parallel when both apply:
                   Jingle (local norms + student tips) and Rudolph (travel
                   rescue + pre-flight check), plus the bought travel agent.
                   Each call has a timeout and backups (common/agents.py).
3. compose()     - turn the agents' JSON into one friendly answer
                   (LLM, or a plain template if the LLM is down).
4. translate()   - if the student's language isn't English, send the
                   answer to the bought translator (backup: our own LLM).
5. credits       - end with a "Credits:" line naming every agent and
                   creator that helped. Type "trace" to see what happened
                   behind the scenes, including any failover.

Run it from the repo root:  python -m agents.northstar
"""

from __future__ import annotations

import asyncio
import os
import re
import time
from urllib.parse import quote as url_quote

from dotenv import load_dotenv
from uagents import Agent, Context, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement,
    ChatMessage,
    chat_protocol_spec,
)

from common.agents import AgentCaller, load_slots
from common.chat import get_text, make_ack, make_text_message, parse_json
from common.llm import ask

try:  # Rudolph's airport table, used to name the city for the weather agent
    from knowledge.airports import AIRPORTS
except ImportError:  # pragma: no cover
    AIRPORTS = {}

load_dotenv()

DEMO_MODE = os.getenv("DEMO_MODE", "0") == "1"
MAP_URL = os.getenv("MAP_URL", "https://magnificent-malabi-f6fb7b.netlify.app/")
AGENT_TIMEOUT = float(os.getenv("AGENT_TIMEOUT", "15"))

LANGUAGES = {
    "hindi": "hi", "arabic": "ar", "mandarin": "zh", "chinese": "zh", "spanish": "es",
    "telugu": "te", "tamil": "ta", "korean": "ko", "japanese": "ja", "vietnamese": "vi",
    "french": "fr", "portuguese": "pt", "bengali": "bn", "urdu": "ur", "nepali": "ne",
}
LANGUAGE_NAMES = {code: name.title() for name, code in LANGUAGES.items()}
LANGUAGE_NAMES["zh"] = "Mandarin Chinese"
LANGUAGE_NAMES["en"] = "English"

caller = AgentCaller()
slots = load_slots()
last_trace: dict[str, list[str]] = {}


# --------------------------------------------------------------------------
# 1. Understand the student's message
# --------------------------------------------------------------------------

UNDERSTAND_SYSTEM = """You route messages for NorthStar, a guide for international students in the US over the winter holidays.
Return JSON with these keys:
intent: one of smalltalk, report_tip, ask_place, travel_problem, preflight, general. smalltalk = greetings, thanks, "who are you", "what can you do", "what were you made for".
place: the store, airport, restaurant or situation the message is about ("" if none). Use airport names like "ORD airport".
question: what the student wants to know, short
tip: for report_tip only, the tip text
language: ISO 639-1 code of the language the student wants the answer in. If they write in English but ask for another language, use that one. Default "en".
airline, flight, from, to, connection_flight, problem, landed, connection_departs: travel_problem fields, "" if unknown. Times as HH:MM 24h.
international: true/false for travel_problem
date (YYYY-MM-DD, year 2026 if not given), destination_country, visa (default "F-1"), returning_to_us (default true): preflight fields."""

AIRLINES = ["United", "Delta", "American", "Southwest", "Alaska", "JetBlue", "Spirit", "Frontier",
            "Air India", "Emirates", "Qatar", "Lufthansa", "British Airways"]
KNOWN_PLACES = ["TJ Maxx", "Costco", "Walmart", "Target", "Trader Joe's", "Whole Foods", "Best Buy",
                "Marshalls", "Ross", "CVS", "Walgreens", "Starbucks", "Safeway", "Macy's"]
COUNTRIES = ["India", "China", "Nigeria", "Vietnam", "Korea", "Japan", "Nepal", "Bangladesh",
             "Pakistan", "Mexico", "Brazil", "Taiwan", "Saudi Arabia", "Iran", "Ghana", "Kenya"]
AIRPORT_CODES = {"JFK", "SFO", "ORD", "LAX", "SJC", "OAK", "SEA", "BOS", "EWR", "IAD", "DFW",
                 "ATL", "DEN", "IAH", "MIA", "PHX", "LAS", "DTW", "MSP", "CLT", "PHL", "DEL",
                 "BOM", "BLR", "HYD", "MAA", "DXB", "DOH", "LHR", "FRA"}
MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def detect_language(text: str) -> str:
    low = text.lower()
    for name, code in LANGUAGES.items():
        if re.search(rf"\b(in|to) {name}\b", low):
            return code
    if re.search(r"[\u0900-\u097F]", text):
        return "hi"
    if re.search(r"[\u0600-\u06FF]", text):
        return "ar"
    if re.search(r"[\u4e00-\u9fff]", text):
        return "zh"
    if re.search(r"[\u0C00-\u0C7F]", text):
        return "te"
    return "en"


def rule_based_understanding(text: str) -> dict:
    """Keyword backup for when the LLM is unavailable. Good enough for the demo prompts."""
    low = text.lower()
    info = {"intent": "general", "place": "", "question": text, "tip": "",
            "language": detect_language(text)}

    codes = [w for w in re.findall(r"\b[A-Z]{3}\b", text) if w in AIRPORT_CODES]
    place = next((p for p in KNOWN_PLACES if p.lower() in low), "")
    if not place and codes:
        place = f"{codes[-1]} airport"
    if not place:
        m = re.search(r"going to (?:the )?([A-Z][\w'&]*(?: [A-Z][\w'&]*)*)", text)
        if m:
            place = m.group(1)
    info["place"] = place

    if re.match(r"\s*(tip|heads up|psa|report)\b[:\-]?", low) or "tip:" in low:
        info["intent"] = "report_tip"
        info["tip"] = re.sub(r"^\s*(tip|heads up|psa|report)\s*[:\-]?\s*", "", text, flags=re.I)
    elif re.search(r"missed|cancel|delay|stranded|connection|landed|lost (my )?bag|overbooked|bumped", low):
        info["intent"] = "travel_problem"
        times = re.findall(r"\b(\d{1,2})[:.](\d{2})\s*(am|pm)?", low)

        def hhmm(t):
            h, m, ap = int(t[0]), t[1], t[2]
            if ap == "pm" and h < 12:
                h += 12
            elif not ap and h < 7:  # "landed 8:15" at night is the demo story; keep as-is
                pass
            return f"{h:02d}:{m}"

        info.update({
            "airline": next((a for a in AIRLINES if a.lower() in low), ""),
            "flight": "", "from": codes[0] if len(codes) > 1 else "",
            "to": codes[-1] if codes else "", "connection_flight": "",
            "problem": "missed connection" if "connection" in low or "missed" in low
            else "cancelled flight" if "cancel" in low else "delayed flight",
            "landed": hhmm(times[0]) if times else "",
            "connection_departs": hhmm(times[1]) if len(times) > 1 else "",
            "international": any(c in low for c in [c.lower() for c in COUNTRIES]) or "international" in low,
        })
        if not place and codes:
            info["place"] = f"{codes[-1]} airport"
    elif re.search(r"flying|fly home|flight (on|is)|before i fly|pack|i-20|i20|passport|visa", low):
        info["intent"] = "preflight"
        date = ""
        m = re.search(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? (\d{1,2})", low)
        if m:
            date = f"2026-{MONTHS[m.group(1)]:02d}-{int(m.group(2)):02d}"
        info.update({
            "date": date, "from": codes[0] if codes else "",
            "destination_country": next((c for c in COUNTRIES if c.lower() in low), ""),
            "visa": "F-1", "returning_to_us": True,
        })
        if not place and codes:
            info["place"] = f"{codes[0]} airport"
    elif place or re.search(r"anything i should know|what should i know|is it normal|going to", low):
        info["intent"] = "ask_place"
    return info


async def understand(text: str) -> dict:
    backup = rule_based_understanding(text)
    info = await ask(text, system=UNDERSTAND_SYSTEM, json_mode=True, fallback=None)
    if not isinstance(info, dict) or info.get("intent") not in {
            "smalltalk", "report_tip", "ask_place", "travel_problem", "preflight", "general"}:
        return backup
    # Fill anything the LLM left out from the rule-based guess.
    for key, value in backup.items():
        if not info.get(key) and value:
            info[key] = value
    # A trip with nothing gone wrong is a pre-flight check, not a disruption.
    if info["intent"] == "travel_problem" and not PROBLEM_WORDS.search(text):
        info["intent"] = "preflight"
        for key, value in rule_based_understanding(text).items():
            if key not in ("intent", "language") and value and not info.get(key):
                info[key] = value
    return info


PROBLEM_WORDS = re.compile(
    r"missed|miss my|cancel|delay|late|stranded|stuck|connection|landed|lost|overbooked|bumped|diverted|"
    r"broke|rebook|refund|compensation|claim|denied boarding|no show|didn'?t make", re.I)


# --------------------------------------------------------------------------
# 2. Gather answers from the helper agents (in parallel, with failover)
# --------------------------------------------------------------------------

def _str(value) -> str:
    """Text fields must be text: the LLM sometimes returns true/false/null for them."""
    return value.strip() if isinstance(value, str) else ""


def disruption_payload(info: dict) -> dict:
    return {
        "action": "disruption",
        "airline": _str(info.get("airline")), "flight": _str(info.get("flight")),
        "from": _str(info.get("from")), "to": _str(info.get("to")),
        "connection_flight": _str(info.get("connection_flight")),
        "problem": _str(info.get("problem")) or "missed connection",
        "landed": _str(info.get("landed")), "connection_departs": _str(info.get("connection_departs")),
        "international": info.get("international") is True,
    }


def preflight_payload(info: dict) -> dict:
    return {
        "action": "preflight", "date": _str(info.get("date")), "from": _str(info.get("from")),
        "destination_country": _str(info.get("destination_country")),
        "visa": _str(info.get("visa")) or "F-1",
        "returning_to_us": info.get("returning_to_us", True) is not False,
    }


def weather_city(info: dict) -> str:
    """The city whose weather matters: where the student is stuck or flying from."""
    for key in ("to", "from"):
        code = (info.get(key) or "").upper()
        if code in AIRPORTS:
            return AIRPORTS[code][0]
    m = re.search(r"\b([A-Z]{3})\b", info.get("place", ""))
    if m and m.group(1) in AIRPORTS:
        return AIRPORTS[m.group(1)][0]
    return ""


def add_bought_jobs(jobs: dict, info: dict):
    """Bought marketplace agents don't speak our JSON, so they get a plain-text
    question and we use their text reply. A role with no address in .env is skipped."""
    city = weather_city(info)
    if slots.get("weather") and city:
        jobs["weather"] = ("weather", f"What is the current weather in {city}?", False)
    if slots.get("travel"):
        jobs["travel"] = ("travel", info.get("raw") or info.get("question", ""), False)


async def gather(ctx: Context, info: dict, trace: list) -> dict:
    """Returns {"jingle": reply, "elf": reply, "weather": text, "travel": text, "used": [slot entries]}."""
    intent = info["intent"]
    place = info.get("place", "")
    jobs = {}

    if intent == "report_tip":
        jobs["jingle"] = ("jingle", {"action": "report", "place": place, "city": info.get("city", ""),
                                     "tip": info.get("tip") or info.get("question", "")}, True)
    elif intent == "ask_place":
        jobs["jingle"] = ("jingle", {"action": "ask", "place": place,
                                     "question": info.get("question", "")}, True)
    elif intent == "travel_problem":
        jobs["elf"] = ("elf", disruption_payload(info), True)
        if place:
            jobs["jingle"] = ("jingle", {"action": "ask", "place": place,
                                         "question": "tips for stranded or connecting travelers"}, True)
        add_bought_jobs(jobs, info)
    elif intent == "preflight":
        jobs["elf"] = ("elf", preflight_payload(info), True)
        if place:
            jobs["jingle"] = ("jingle", {"action": "ask", "place": place,
                                         "question": "airport tips for international students flying home"}, True)
        add_bought_jobs(jobs, info)
    else:  # general holiday question: ask Jingle about the situation anyway
        jobs["jingle"] = ("jingle", {"action": "ask", "place": place or "holiday",
                                     "question": info.get("question", "")}, True)

    # Grandma Cocoa (bought): a warm one-liner for new tips and holiday/etiquette questions
    if slots.get("cocoa") and intent in ("report_tip", "ask_place", "general"):
        # Cocoa Critic reviews marketplace agents, so she reviews the agent that answers: Jingle
        jobs["cocoa"] = ("cocoa", "Quote only: Jingle", False, COCOA_TIMEOUT)

    names = list(jobs)
    results = await asyncio.gather(*[
        caller.call_role(ctx, slots, job[0], job[1], trace, expect_json=job[2],
                         timeout=job[3] if len(job) > 3 else AGENT_TIMEOUT)
        for job in jobs.values()
    ])
    out = {"used": []}
    for name, (reply, entry) in zip(names, results):
        if name == "cocoa":
            quote = cocoa_quote(reply)
            if reply and not re.search(r"(?im)^\W*quote\W*:", str(reply)):
                ctx.logger.info(f"Cocoa reply had no Quote line, used her first sentences. Raw: {str(reply)[:300]!r}")
            if quote:  # credit Cocoa only when we actually use its words
                out["cocoa"] = quote
                out["used"].append(entry)
            continue
        out[name] = reply
        if entry:
            out["used"].append(entry)
    return out


COCOA_TIMEOUT = float(os.getenv("COCOA_TIMEOUT", "25"))


def cocoa_quote(reply) -> str:
    """Grandma Cocoa's warm line: her 'Quote:' line if there is one, otherwise her first
    1-2 sentences. Returns "" (line skipped) if nothing clean is left."""
    text = str(reply or "").strip()
    if not text:
        return ""
    m = re.search(r"(?im)^\W*quote\W*:\s*(.+)$", text)
    if m and clean_cocoa(m.group(1)):
        return clean_cocoa(m.group(1))
    # No Quote line: take the first sentences, skipping markdown and labels like "Marshmallows: 4/5"
    plain = re.sub(r"[*_#>`]+", "", text)
    plain = re.sub(r"(?im)^\s*(marshmallows|rating|score)\b.*$", "", plain)
    plain = re.sub(r"(?im)^\s*[A-Za-z ]{2,20}:\s*", "", plain)  # drop "Proud of:" style labels
    plain = re.sub(r"\s+", " ", plain)
    return clean_cocoa(" ".join(re.split(r"(?<=[.!?])\s+", plain.strip())[:2]))


COCOA_SELF_TALK = re.compile(r"(?i)\b(wait|that'?s not right|let me (try|redo|fix)|actually,|hmm+|oops|as an ai)\b")


def clean_cocoa(text: str) -> str:
    text = re.split(r"\s*[-–—]+\s*grandma cocoa\b", text, flags=re.I)[0]  # drop "- Grandma Cocoa, ..." and after
    text = re.sub(r"[\"“”*_]", "", text)  # stray quote marks / markdown
    sentences = [x for x in re.split(r"(?<=[.!?])\s+", text.strip()) if x and not COCOA_SELF_TALK.search(x)]
    text = trim_sentences(" ".join(sentences))
    return text if len(text) >= 20 else ""


def trim_sentences(text: str, limit: int = 220) -> str:
    """Shorten to whole sentences that fit in `limit` characters (never cut mid-sentence)."""
    text = text.strip()
    if len(text) <= limit:
        return text
    out = ""
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        if len(out) + len(sentence) + 1 > limit:
            break
        out = f"{out} {sentence}".strip()
    return out or text.split(". ")[0].rstrip(".") + "."


# --------------------------------------------------------------------------
# 3. Compose one friendly answer
# --------------------------------------------------------------------------

COMPOSE_SYSTEM = """You are NorthStar, a warm, practical guide for international students in their first American winter.
Write ONE answer from the helper agents' results below. Rules:
- Lead with what the student should do or expect. Short paragraphs or bullets, under 180 words.
- Never write "reported by students" and never list student tips yourself: NorthStar adds them after your text. Never mention this rule.
- For a place question, write only a short, friendly 1-2 sentence intro.
- For a general question (not about a place or a flight), answer in 2-4 sentences.
- Travel rights are guidance only: say the student sends the claim, and to confirm with the airline.
- Never invent rights or facts that are not in the results. If results are empty, give careful general advice and say so.
- "weather" and "travel" results are plain text from marketplace agents: use the useful parts (e.g. snow may mean more delays), keep it short.
- Do not add a credits line; it is added later."""


FALLBACK_SYSTEM = """You are NorthStar, a warm, practical guide for international students in their first American winter.
Your helper agents are offline, so answer from general knowledge only. Rules:
- Under 150 words. Lead with what to do right now.
- Do NOT say "reported by students" and do NOT invent student tips, reports or statistics.
- Do NOT claim specific legal rights or compensation. Say to confirm with the airline or official sources.
- Do not add a credits line."""


STUDENT_TIPS_HEADING = "🎓 From students who've been there:"


def student_tips(res: dict) -> list:
    """Real crowd tips from Jingle (empty if Jingle only had general advice)."""
    jingle = res.get("jingle") or {}
    if "not student reported" in str(jingle.get("source", "")).lower():
        return []
    return [t for t in jingle.get("tips") or [] if isinstance(t, dict) and t.get("tip")]


def student_tips_block(res: dict, limit: int = 4) -> str:
    tips = student_tips(res)[:limit]
    if not tips:
        return ""
    lines = []
    for t in tips:
        n = t.get("reports") or 0
        lines.append(f"- {t['tip'].strip()}" + (f" ({n} students)" if n and n > 1 else ""))
    # Markdown: bold heading, blank line, one "- " bullet per line (renders as a list in ASI:One/Agentverse)
    return f"**{STUDENT_TIPS_HEADING}**\n\n" + "\n".join(lines)


def _bullets(items, limit=5):
    lines = []
    for item in (items or [])[:limit]:
        if isinstance(item, dict):
            text = item.get("item") or item.get("tip") or ""
            extra = item.get("why") or (f"reported by {item['reports']} students" if item.get("reports") else "")
            lines.append(f"- {text}" + (f" ({extra})" if extra else ""))
        else:
            lines.append(f"- {item}")
    return "\n".join(lines)


def template_answer(info: dict, res: dict) -> str:
    """Plain answer built straight from the agents' JSON, used when the LLM is down."""
    parts = []
    jingle, elf = res.get("jingle"), res.get("elf")
    intent = info["intent"]
    if intent == "report_tip" and jingle:
        parts.append(f"Thanks! I saved your tip for {jingle.get('place') or info.get('place')}: "
                     f"\"{jingle.get('cleaned_tip', info.get('tip', ''))}\" "
                     "The next student who asks about this place will get the heads up.")
    if elf and "rights" in elf:
        parts.append("Here's what you can ask for:\n" + _bullets(elf.get("rights")))
        if elf.get("rebooking"):
            parts.append("Rebooking options:\n" + _bullets(elf.get("rebooking")))
        if elf.get("next_steps"):
            parts.append("Next steps:\n" + _bullets(elf.get("next_steps")))
        if elf.get("claim_draft"):
            parts.append("I drafted a claim email you can send:\n\n" + elf["claim_draft"])
        parts.append(elf.get("disclaimer", "Guidance only; you send the claim."))
    if elf and "checklist" in elf:
        parts.append("Before you fly, check:\n" + _bullets(elf.get("checklist"), 8))
        if elf.get("packing"):
            parts.append("Packing:\n" + _bullets(elf.get("packing")))
        if elf.get("warnings"):
            parts.append("Watch out:\n" + _bullets(elf.get("warnings")))
    if jingle and intent != "report_tip":
        if student_tips(res):
            if intent == "ask_place":
                parts.insert(0, f"Here's your heads up for {info.get('place') or 'that'} 👇")
        elif jingle.get("summary"):
            parts.append(f"Heads up: {jingle['summary']} (general advice, not reported by students)")
    if res.get("weather"):
        parts.append("Weather right now:\n" + str(res["weather"]).strip())
    if res.get("travel"):
        parts.append("Travel ideas:\n" + str(res["travel"]).strip())
    return "\n\n".join(p for p in parts if p)


def clean_label(text: str) -> str:
    """Remove any "reported by students" wording the LLM added on its own."""
    text = re.sub(r"(?im)^[\s*#_-]*reported by students[\s*_:]*$\n?", "", text)  # heading-only lines
    text = re.sub(r"(?i)\s*\(?reported by students\)?:?", "", text)
    # Drop any line where the LLM echoed our instructions back
    text = re.sub(r"(?im)^.*(will be listed|do not repeat|don't repeat|listed (below|separately)|after your text).*\n?", "", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


async def compose(info: dict, res: dict, text: str, trace: list) -> str:
    helper_results = {k: v for k, v in res.items() if k not in ("used", "cocoa") and v}
    if not helper_results:
        own = await ask(f"Student message: {text}", system=FALLBACK_SYSTEM, fallback=None)
        if own:
            # Never claim crowd tips we don't have: drop any line that says "reported by students".
            own = clean_label(own)
            trace.append("no helper agent answered; NorthStar answered with its own LLM")
            return own + "\n\n(My helper agents were unreachable, so this is general advice from NorthStar.)"
        trace.append("no helper agent answered and the LLM is down; sent a safe canned answer")
        return ("Sorry, my helper agents and my AI are both unreachable right now. "
                "For travel problems, go to your airline's service desk and ask about rebooking, "
                "meal vouchers and a hotel. Please try me again in a minute.")
    tips_block = student_tips_block(res)
    template = template_answer(info, res)
    if tips_block:
        template = (template + "\n\n" + tips_block).strip()
    # The LLM never sees Jingle's tips: NorthStar lists them itself, once, under one heading.
    for_llm = dict(helper_results)
    if tips_block and info["intent"] != "report_tip":
        del for_llm["jingle"]  # the tips are added below; COMPOSE_SYSTEM tells the LLM not to write any
    prompt = (f"Student message: {text}\nDetected intent: {info['intent']}\n"
              f"Helper agent results: {for_llm}")
    answer = await ask(prompt, system=COMPOSE_SYSTEM, fallback=None)
    if answer is None:
        trace.append("LLM unavailable for writing; used the plain template")
        return template
    answer = clean_label(answer)
    if tips_block:
        answer = answer.rstrip() + "\n\n" + tips_block
    # Keep the claim draft word for word: it's what the student will send.
    claim = (res.get("elf") or {}).get("claim_draft")
    if claim and info["intent"] == "travel_problem" and claim[:40] not in answer:
        answer += "\n\nClaim email draft (you send it):\n\n" + claim
    return answer


# --------------------------------------------------------------------------
# 4. Translate if needed
# --------------------------------------------------------------------------

async def translate(ctx: Context, text: str, lang: str, trace: list, used: list) -> str:
    if not lang or lang == "en":
        return text
    language = LANGUAGE_NAMES.get(lang, lang)
    if slots.get("translator"):
        # Adapter for the bought translator. Its exact format is unknown until we buy it:
        # adjust this prompt (or send JSON) once we see how it likes to be called.
        reply, entry = await caller.call_role(
            ctx, slots, "translator", f"Translate the following text to {language}. Reply with only the translation.\n\n{text}",
            trace, expect_json=False, timeout=AGENT_TIMEOUT)
        if reply:
            used.append(entry)
            return reply
    own = await ask(text, system=f"Translate into {language}. Keep names, flight numbers and the email draft format. Reply with only the translation.",
                    fallback=None)
    if own:
        trace.append(f"translated to {language} with NorthStar's own LLM")
        return own
    trace.append(f"could not translate to {language}; replied in English")
    return text + f"\n\n(Sorry, I couldn't translate this into {language} right now.)"


# --------------------------------------------------------------------------
# 5. Credits + the full pipeline
# --------------------------------------------------------------------------

def credits_line(used: list) -> str:
    ours, bought = ["NorthStar"], []
    for entry in used:
        if entry.get("creator") == "our team":
            if entry["name"] not in ours:
                ours.append(entry["name"])
        else:
            label = f"{entry['name']} by {entry['creator']}"
            if label not in bought:
                bought.append(label)
    line = "Credits: " + ", ".join(ours) + " (our team)"
    if bought:
        line += "; " + "; ".join(bought)
    return line


INTRO = """Hi, I'm NorthStar ⭐ I help international students with their first American holiday season:
- 🛍️ the unwritten rules at stores, restaurants and holiday parties
- ✈️ what to do when a flight is delayed, cancelled or you miss a connection
- 🧳 a pre-flight check before you fly home (passport, I-20, visa)

Try: "Going to TJ Maxx tonight, anything I should know?" or "My flight landed 8:15 and my connection was 8:20.\""""

THANKS = "You're welcome! 🎄 Ask me anytime, and safe travels."

SMALLTALK = re.compile(
    r"^\s*(hi+|hello+|hey+|yo|hiya|howdy|good (morning|afternoon|evening)|namaste|hola|sup|what'?s up|help|start)\W*$"
    r"|who are you|what are you|what can you do|what do you do|what (were|are) you (made|built|for)"
    r"|how can you help|what is northstar|tell me about yourself", re.I)
THANKS_RE = re.compile(r"^\s*(thanks?( you)?|thx|ty|thank u|great|cool|ok(ay)?|awesome)\W*$", re.I)


def smalltalk_reply(text: str) -> str | None:
    """Greetings and "what can you do" get a short intro, with no helper agents called."""
    if THANKS_RE.search(text):
        return THANKS
    if SMALLTALK.search(text):
        return INTRO
    return None


# --------------------------------------------------------------------------
# 0. Privacy: redact personal data before it goes to the AI or other agents
# --------------------------------------------------------------------------

REDACTOR_TIMEOUT = float(os.getenv("REDACTOR_TIMEOUT", "12"))
PII_PATTERNS = {
    "email address": r"[\w.+-]+@[\w-]+\.[\w.]+",
    "SSN": r"\b\d{3}-\d{2}-\d{4}\b",
    "SEVIS/I-20 number": r"\bN\d{10}\b",
    "phone number": r"(?<!\w)(\+?\d{1,3}[\s.-]?)?\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}\b",
    "passport/visa number": r"\b(?=[A-Z0-9]*\d)[A-Z]{1,2}\d{6,9}\b",
    "street address": r"\b\d{1,5}\s+(?:[A-Z][a-z]+\s){1,3}(?:St|Street|Ave|Avenue|Rd|Road|Blvd|Dr|Drive|Ln|Lane|Way|Ct|Court)\b\.?",
}


def find_pii(text: str) -> list[str]:
    return [kind for kind, pat in PII_PATTERNS.items() if re.search(pat, text)]


def local_redact(text: str) -> str:
    for kind, pat in PII_PATTERNS.items():
        text = re.sub(pat, f"[{kind} removed]", text)
    return text


def redactor_text(reply: str) -> str:
    """The bought Redactor replies with redacted text plus a list of what it removed.
    Keep the redacted text, whatever order the two parts come in."""
    reply = (reply or "").strip()
    labelled = re.search(r"(?is)redacted(?: text| message| version)?\s*[:\-]\s*(.+?)(?:\n\s*\n|\n\W*(?:removed|items)\b|$)", reply)
    if labelled and labelled.group(1).strip():
        return labelled.group(1).strip().strip('"')
    before_list = re.split(r"(?im)^\W*(removed|redacted items|items removed|what i removed)\b", reply)[0].strip()
    if before_list:
        return before_list
    # List came first: use the paragraph that holds placeholders like [REDACTED] / [PHONE]
    paras = [p.strip() for p in re.split(r"\n\s*\n", reply) if p.strip()]
    marked = [p for p in paras if re.search(r"\[[A-Z_ /-]+\]|redacted", p, re.I) and not re.match(r"(?i)\W*(removed|items)", p)]
    return (marked or paras or [reply])[-1]


async def redact(ctx: Context, text: str, trace: list, used: list, removed: list) -> str:
    kinds = find_pii(text)
    if not kinds:
        return text
    if slots.get("redactor"):
        reply, entry = await caller.call_role(ctx, slots, "redactor", text, trace,
                                              expect_json=False, timeout=REDACTOR_TIMEOUT)
        if reply:
            ctx.logger.info(f"Redactor raw reply: {reply[:200]!r}")
            cleaned = redactor_text(reply) or text
            if find_pii(cleaned):  # belt and braces: anything it missed, we remove locally
                cleaned = local_redact(cleaned)
            used.append(entry)
            trace.append(f"privacy: removed {', '.join(kinds)} before sharing (Redactor)")
            removed.extend(kinds)
            return cleaned
    trace.append(f"privacy: removed {', '.join(kinds)} before sharing (NorthStar's own rules)")
    removed.extend(kinds)
    return local_redact(text)


def privacy_line(removed: list, by_redactor: bool) -> str:
    if not removed:
        return ""
    items = " and ".join([", ".join(removed[:-1]), removed[-1]] if len(removed) > 1 else removed)
    who = " (with Need-to-Know Redactor)" if by_redactor else ""
    return f"🔒 I removed your {items} before sharing your message with other agents{who}."


# --------------------------------------------------------------------------
# Health check: "are your agents working?" -> Kingmaker Scout (bought) tests Jingle and Rudolph live
# --------------------------------------------------------------------------

HEALTH_RE = re.compile(
    r"are (your|the|all) (helper )?agents (working|up|ok|okay|alive|online|running)|health ?check|"
    r"^\W*status\W*$|agent status|scorecard|test (your|the) agents|is (jingle|rudolph) (working|up|online)", re.I)
KINGMAKER_TIMEOUT = float(os.getenv("KINGMAKER_TIMEOUT", "40"))
HEALTH_TARGETS = [("jingle", "Jingle 🔔"), ("elf", "Rudolph 🦌")]


def short_scorecard(text: str, limit: int = 350) -> str:
    lines = [re.sub(r"[*_#`]+", "", ln).strip() for ln in str(text).splitlines()]
    lines = [ln for ln in lines if ln]
    out = []
    for ln in lines:
        if sum(len(x) for x in out) + len(ln) > limit:
            break
        out.append(ln)
    return "\n".join(f"- {ln}" for ln in (out or lines[:1]))


async def self_ping(ctx: Context, role: str, trace: list) -> str:
    """Backup when Kingmaker can't be reached: NorthStar pings the agent itself."""
    entry = (slots.get(role) or [None])[0]
    if not entry:
        return "- not configured"
    probe = ({"action": "ask", "place": "TJ Maxx", "question": "health check"} if role == "jingle" else
             {"action": "preflight", "date": "2026-12-20", "from": "SFO", "destination_country": "India",
              "visa": "F-1", "returning_to_us": True})
    t0 = time.monotonic()
    try:
        await caller.call(ctx, entry["address"], probe, timeout=AGENT_TIMEOUT)
        return f"- ✅ replied in {time.monotonic() - t0:.1f}s (NorthStar's own ping)"
    except Exception:
        return f"- ❌ no reply in {AGENT_TIMEOUT:.0f}s (NorthStar's own ping)"


async def health_check(ctx: Context, trace: list) -> str:
    trace.append("intent=health_check")
    targets = [(role, label, slots[role][0]["address"]) for role, label in HEALTH_TARGETS if slots.get(role)]
    used, cards = [], {}
    if slots.get("kingmaker") and targets:
        results = await asyncio.gather(*[
            caller.call_role(ctx, slots, "kingmaker", f"Review {addr}", trace,
                             expect_json=False, timeout=KINGMAKER_TIMEOUT)
            for _, _, addr in targets])
        replies = [(r, e) for r, e in results if r]
        # Two questions went to the same agent at once: match each scorecard to the address it mentions.
        for role, _, addr in targets:
            for r, e in list(replies):
                if addr[:16] in r or addr in r:
                    cards[role] = r
                    replies.remove((r, e))
                    used.append(e)
                    break
        for role, _, _ in targets:  # anything unmatched: keep the order we asked in
            if role not in cards and replies:
                r, e = replies.pop(0)
                cards[role] = r
                used.append(e)
    lines = ["🩺 **Agent health check**" + (" (tested live by Kingmaker Scout)" if cards else ""), ""]
    for role, label, _ in targets:
        body = short_scorecard(cards[role]) if role in cards else await self_ping(ctx, role, trace)
        lines.append(f"**{label}**\n{body}\n")
    if not targets:
        lines.append("No helper agents are configured in .env yet.")
    seen = []
    for e in used:
        if e not in seen:
            seen.append(e)
    return "\n".join(lines).rstrip() + "\n\n" + credits_line(seen)


async def run_pipeline(ctx: Context, text: str, language_override: str = "") -> tuple[str, list]:
    t0 = time.monotonic()
    trace: list[str] = []
    quick = smalltalk_reply(text)
    if quick:
        return quick, ["intent=smalltalk (answered directly, no helper agents)"]
    if HEALTH_RE.search(text):
        return await health_check(ctx, trace), trace
    redact_used: list = []
    removed: list = []
    text = await redact(ctx, text, trace, redact_used, removed)  # before the AI or any other agent sees it
    info = await understand(text)
    info["raw"] = text
    if language_override:
        info["language"] = language_override
    if info["intent"] == "smalltalk":
        return INTRO, ["intent=smalltalk (answered directly, no helper agents)"]
    trace.append(f"intent={info['intent']} place={info.get('place') or '-'} language={info.get('language', 'en')}")
    res = await gather(ctx, info, trace)
    answer = await compose(info, res, text, trace)
    if res.get("cocoa"):
        answer += f"\n\n🍫 Grandma Cocoa says: “{res['cocoa']}”"
    used = redact_used + list(res["used"])
    note = privacy_line(removed, bool(redact_used))
    if note:
        answer = f"{note}\n\n{answer}"
    answer = await translate(ctx, answer, info.get("language", "en"), trace, used)
    trace.append(f"total {time.monotonic() - t0:.1f}s")
    place = (res.get("jingle") or {}).get("place") or info.get("place") or ""
    if res.get("jingle") and place and info["intent"] in ("ask_place", "report_tip", "travel_problem"):
        answer += f"\n\n🗺 See it on the student map: {MAP_URL}?place={url_quote(place)}"
    return f"{answer}\n\n{credits_line(used)}", trace


def format_trace(trace: list) -> str:
    return "Trace (what happened behind the scenes):\n" + "\n".join(f"  {i + 1}. {t}" for i, t in enumerate(trace))


async def handle_request(ctx: Context, sender: str, text: str):
    data = parse_json(text)
    lang = ""
    if data is not None:
        if data.get("action") != "guide" or not data.get("text"):
            await ctx.send(sender, make_text_message('NorthStar accepts {"action":"guide","text":"...","language":"hi"} or plain text.'))
            return
        text, lang = data["text"], data.get("language", "")

    if text.strip().lower() in {"trace", "show trace", "/trace"}:
        trace = last_trace.get(sender)
        reply = format_trace(trace) if trace else "No trace yet. Ask me something first."
        await ctx.send(sender, make_text_message(reply, end_session=False))
        return

    try:
        reply, trace = await run_pipeline(ctx, text, lang)
    except Exception as exc:  # never leave a student without an answer
        ctx.logger.exception("pipeline failed")
        reply, trace = ("Sorry, something went wrong on my side. Please try again.", [f"error: {exc!r}"])
    last_trace[sender] = trace
    ctx.logger.info(format_trace(trace))
    if DEMO_MODE:
        reply += "\n\n" + format_trace(trace)
    # end_session=False keeps the chat open, so the student can type a follow-up in Agentverse/ASI:One
    await ctx.send(sender, make_text_message(reply, end_session=False))


# --------------------------------------------------------------------------
# The uAgent itself
# --------------------------------------------------------------------------

chat = Protocol(spec=chat_protocol_spec)
_tasks: set = set()


def known_agent_addresses() -> set:
    return {e["address"] for entries in slots.values() for e in entries}


@chat.on_message(ChatMessage)
async def on_chat(ctx: Context, sender: str, msg: ChatMessage):
    await ctx.send(sender, make_ack(msg))
    text = get_text(msg)
    if not text:
        return
    # (a) A reply from an agent we called: wake up the code waiting for it.
    if caller.resolve(sender, text):
        return
    # A late reply from one of our agents (after we gave up on it): ignore it,
    # never treat it as a new question, or two agents could loop forever.
    if sender in known_agent_addresses():
        ctx.logger.info(f"late reply from {sender[:16]}..., ignored")
        return
    # (b) A new request from a student. Run it in the background so this
    # handler returns and the agent can receive the helper agents' replies.
    task = asyncio.create_task(handle_request(ctx, sender, text))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


@chat.on_message(ChatAcknowledgement)
async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    pass


def build_agent(**overrides) -> Agent:
    options = dict(
        name="northstar",
        seed=os.getenv("NORTHSTAR_SEED", "northstar-dev-seed-change-me"),
        port=8000,
        mailbox=True,
        description=("NorthStar guides international students through their first American holiday season: "
                     "unwritten local rules (stores, airports, tipping, holiday dinners) and help when travel "
                     "breaks (missed connections, cancellations, pre-flight checks)."),
    )
    options.update(overrides)
    agent = Agent(**options)
    agent.include(chat, publish_manifest=True)
    return agent


if __name__ == "__main__":
    agent = build_agent()
    print(f"NorthStar address: {agent.address}")
    print(f"Agents loaded from slots.json: { {k: len(v) for k, v in slots.items()} }")
    agent.run()
