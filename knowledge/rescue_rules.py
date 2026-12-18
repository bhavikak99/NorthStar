"""Grounded rules for Rudolph (Rescue). Each rule cites where it comes from; Rudolph never invents rights.

Checked Dec 18 2026 against:
- US DOT refund rule, 14 CFR 260 (transportation.gov/briefing-room/what-airline-passengers-need-know-about-dots-automatic-refund-rule)
- DOT Airline Customer Service Dashboard (transportation.gov/airconsumer/airline-customer-service-dashboard):
  commitments are voluntary per airline; DOT enforces what each airline promises in its own plan
- DOT denied boarding rules, 14 CFR 250
- EU261 / UK261 / Canada APPR (see intl_rights.py)
"""
from .airports import AIRPORTS, ALL_CARRIERS, label

DOT_DASHBOARD = "https://www.transportation.gov/airconsumer/airline-customer-service-dashboard"
DOT_REFUNDS = "https://www.transportation.gov/briefing-room/what-airline-passengers-need-know-about-dots-automatic-refund-rule"
DOT_HELP = "https://www.transportation.gov/flighthelp"

AIRLINE_NAMES = {
    "united": "United", "american": "American", "delta": "Delta", "alaska": "Alaska", "jetblue": "JetBlue",
    "southwest": "Southwest", "spirit": "Spirit", "frontier": "Frontier", "hawaiian": "Hawaiian",
    "allegiant": "Allegiant", "air india": "Air India", "emirates": "Emirates", "qatar": "Qatar Airways",
    "lufthansa": "Lufthansa", "british airways": "British Airways", "air france": "Air France", "klm": "KLM",
    "turkish": "Turkish Airlines", "etihad": "Etihad", "air canada": "Air Canada", "indigo": "IndiGo",
    "singapore airlines": "Singapore Airlines", "cathay": "Cathay Pacific", "ana": "ANA", "jal": "JAL",
    "virgin atlantic": "Virgin Atlantic", "aer lingus": "Aer Lingus", "swiss": "SWISS", "iberia": "Iberia",
}
NAME_TO_CODE = {"United": "UA", "American": "AA", "Delta": "DL", "Alaska": "AS", "JetBlue": "B6", "Southwest": "WN",
                "Spirit": "NK", "Frontier": "F9", "Hawaiian": "HA", "Allegiant": "G4",
                **{v: k for k, v in ALL_CARRIERS.items()}}
US_DASHBOARD_AIRLINES = {"United", "American", "Delta", "Alaska", "JetBlue", "Southwest", "Frontier", "Hawaiian", "Allegiant"}


def is_us(code: str | None) -> bool:
    return code in AIRPORTS and AIRPORTS[code][2] == "US"


def problem_kind(problem: str) -> str:
    p = (problem or "").lower()
    if "cancel" in p:
        return "cancellation"
    if any(w in p for w in ("bump", "overbook", "denied boarding", "oversold")):
        return "bumped"
    if any(w in p for w in ("bag", "luggage", "suitcase")):
        return "bag"
    if "connect" in p or "missed" in p:
        return "missed_connection"
    return "delay"


def us_rights(kind: str, airline: str | None, international: bool, us_carrier: bool = True) -> list[str]:
    r: list[str] = []
    if kind in ("missed_connection", "delay", "cancellation"):
        if kind == "missed_connection":
            r.append("If both flights are on one ticket (one confirmation code), the airline rebooks you on its next "
                     "available flight at no extra cost. Separate tickets have no such protection.")
        r.append("Refund: if the airline cancels, or delays you 3h+ on a domestic flight (6h+ international), and you "
                 "decline the new option, you're owed a full cash refund, even on a non-refundable ticket "
                 f"(DOT rule, 14 CFR 260). Source: {DOT_REFUNDS}")
        r.append("There's no US law requiring cash compensation for delays or missed connections.")
        if not us_carrier:
            r.append(f"Meals and hotel: ask {airline or 'the airline'} what it provides under its conditions of carriage, "
                     "and get any refusal in writing. (The DOT dashboard only covers US airlines.)")
        dash = (f"{airline} has published commitments on the DOT dashboard" if airline in US_DASHBOARD_AIRLINES
                else "Many large US airlines publish commitments on the DOT dashboard")
        if us_carrier:
            r.append(f"Meals and hotel: {dash}. When the delay is the airline's fault (crew, maintenance), these usually "
                 "include a meal voucher for a long delay and a hotel if you're stranded overnight. Weather and air "
                 f"traffic control delays usually aren't covered. Check your airline: {DOT_DASHBOARD}")
    if kind == "bumped":
        r.append("Bumped involuntarily from an oversold flight: DOT rules (14 CFR 250) require a written statement of "
                 "your rights and, depending on how late you arrive, compensation of up to 4x your one-way fare (with "
                 "a cap). Ask for it in cash or a check; you can refuse a voucher.")
    if kind == "bag":
        r.append("Delayed or lost bag: file a report at the airline's baggage desk before leaving the airport and keep "
                 "the file reference. Airlines must cover reasonable costs while you wait (toiletries, a change of "
                 "clothes; keep receipts) and refund the checked-bag fee if the bag is significantly delayed.")
    if international:
        r.append("On international trips the Montreal Convention also lets you claim proven costs caused by the delay "
                 "(meals, hotel, a replacement ticket). Keep every receipt.")
    return r


def rebooking(kind: str, airline: str | None, to_code: str | None, final: str | None) -> list[str]:
    a = airline or "your airline"
    dest = label(final) if final else "your destination"
    opts = [
        f"Open the {a} app first: if you missed the connection it may have rebooked you already, or let you pick a "
        "new flight in a few taps.",
        f"Get in line at the {a} customer service / transfer desk, and call {a} at the same time. Whoever answers "
        "first wins.",
        f"Ask for the next {a} flight to {dest}, and whether they can put you on a partner airline if theirs is much later.",
        "Ask to be put on standby for an earlier flight while keeping your confirmed seat on the later one.",
        "If the next option is tomorrow, ask for a hotel and meal voucher. If they won't give one, ask for the "
        "reason in writing.",
    ]
    if kind == "bag":
        opts = ["Go to the baggage service desk before leaving the airport and file a report (get a file reference).",
                "Give the address where you'll be tonight so they can deliver it."]
    return opts


def claim_email(f: dict, kind: str) -> str:
    airline = f.get("airline") or "[Airline]"
    flight = f.get("flight") or "[flight number]"
    conn = f.get("connection_flight")
    date = f.get("date") or "[date]"
    dest = label(f.get('final_destination') or f.get('to')) if (f.get('final_destination') or f.get('to')) else "[destination]"
    route = (f"{label(f.get('from'))} to {dest}" if f.get("from") else f"[origin] to {dest}")
    what = {
        "missed_connection": f"my flight {flight} arrived late at {label(f.get('to'))}"
                             + (f" (landed {f['landed']})" if f.get("landed") else "")
                             + f", so I missed my connecting flight {conn or '[connecting flight]'}"
                             + (f" (departed {f['connection_departs']})" if f.get("connection_departs") else ""),
        "cancellation": f"my flight {flight} was cancelled",
        "delay": f"my flight {flight} was significantly delayed",
        "bumped": f"I was denied boarding on flight {flight} because it was oversold",
        "bag": f"my checked bag on flight {flight} did not arrive (file reference [file ref])",
    }[kind]
    asks = ["reimbursement of the reasonable expenses I had because of this (meals, hotel and local transport; receipts attached)",
            "written confirmation of the cause of the disruption"]
    if kind in ("cancellation", "delay"):
        asks.insert(0, "a full refund of the unused portion of my ticket, as I declined the alternative offered "
                       "[delete if you accepted the rebooking]")
    if kind == "bumped":
        asks.insert(0, "the denied boarding compensation required by 14 CFR Part 250, paid by check or bank transfer")
    if kind == "bag":
        asks.insert(0, "a refund of my checked-bag fee and reimbursement of essential items I had to buy")
    bullets = "\n".join(f"- {a}" for a in asks)
    return (f"Subject: Reimbursement request, {flight} on {date}, booking [confirmation code]\n\n"
            f"Dear {airline} Customer Relations,\n\n"
            f"I was travelling from {route} on {date} (booking [confirmation code]). Unfortunately, {what}.\n\n"
            f"I would be grateful for:\n{bullets}\n\n"
            "I'm an international student, and this disruption caused me unexpected costs during my winter break. "
            "Thank you for your help. I look forward to your reply.\n\n"
            "Kind regards,\n[Your full name]\n[Email] · [Phone]")


def next_steps(kind: str, gap_min: int | None) -> list[str]:
    steps = []
    if kind == "missed_connection" and gap_min is not None and gap_min < 30:
        steps.append(f"With only {gap_min} min between landing and departure, assume the connection is gone and start "
                     "rebooking now. Boarding doors usually close 10–15 min before departure.")
    steps += ["Screenshot the app showing the delay and keep your boarding passes.",
              "Keep receipts for food, hotel, rides and any essentials.",
              "Text your host or family your new arrival time, and tell your DSO if you'll miss a deadline.",
              "Send the claim email within a few days, from the same email address as your booking."]
    return steps
