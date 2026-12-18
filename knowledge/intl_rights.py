"""Passenger-rights rules of thumb for delays and missed connections.

Sources (checked Dec 2026): Regulation (EC) 261/2004 + CJEU case law (Folkerts C-11/11 on missed
connections); UK261 (retained); Canada APPR (rppa-appr.ca/eng/compensation); US DOT automatic refund
rule, 14 CFR 260 (transportation.gov). This is guidance for a stressed traveller, not legal advice.
"""
from .airports import AIRPORTS, EU_CARRIERS, UK_CARRIERS, distance_km, label


def region(code: str | None) -> str:
    return AIRPORTS[code][2] if code in AIRPORTS else "OTHER"


def _band(km: float, intra: bool) -> int:
    if km <= 1500:
        return 0
    if km <= 3500 or intra:
        return 1
    return 2


def assess(origin: str | None, final_dest: str | None, carrier: str | None,
           arrival_delay_h: float | None, single_ticket: bool = True) -> list[str]:
    """Returns bullet lines describing which rules likely apply and what they give."""
    out: list[str] = []
    o, d = region(origin), region(final_dest)
    km = distance_km(origin, final_dest) if origin and final_dest else None
    delay_txt = f"{arrival_delay_h:.1f}h" if arrival_delay_h is not None else "unknown"

    eu = o == "EU" or (d == "EU" and carrier in EU_CARRIERS)
    uk = o == "UK" or (d == "UK" and carrier in {**UK_CARRIERS, **EU_CARRIERS})
    if not origin:
        out.append("I don't know where your journey started, so I'm guessing which rules apply. "
                   "Tell me your departure airport for a firmer answer.")

    if eu or uk:
        name = "EU261" if eu else "UK261"
        amounts = ["€250", "€400", "€600"] if eu else ["£220", "£350", "£520"]
        out.append(f"**{name} likely applies** (journey {label(origin)} → {label(final_dest)}"
                   + (f", about {km:,.0f} km" if km else "") + ").")
        if km:
            band = _band(km, intra=(o == d == "EU"))
            care_h = [2, 3, 4][band]
            out.append(f"• Care: meals and refreshments once you're delayed {care_h}h+, two calls/emails, "
                       "and a hotel plus transport if you're stuck overnight. This is owed even in bad weather.")
            if arrival_delay_h is None or arrival_delay_h >= 3:
                comp = amounts[band]
                extra = " (can be halved if a reroute gets you there 3–4h late)" if band == 2 else ""
                out.append(f"• Compensation: {comp} per person if you reach {label(final_dest)} 3h+ late "
                           f"(your estimate: {delay_txt}){extra}, unless the cause was extraordinary "
                           "(weather, air traffic control, security). Technical faults and airline staff strikes "
                           "usually still pay.")
            else:
                out.append(f"• Compensation needs a 3h+ delay at your final destination; you're at {delay_txt} so far. "
                           "Keep track of when you actually land.")
        out.append("• Rerouting: the airline must get you to your destination at the earliest opportunity "
                   "(or refund you if the delay passes 5h and you no longer want to travel).")
        if single_ticket:
            out.append("• Missed connection on one booking: rights are based on your delay at the *final* destination.")
    if o == "CA" or d == "CA":
        out.append("**Canada APPR likely applies.** If the delay is within the airline's control (and not for "
                   "safety), large airlines owe CAD 400 (3–6h late), 700 (6–9h) or 1,000 (9h+); small airlines "
                   "CAD 125/250/500. You're also owed rebooking and, for long waits, food and a hotel.")
    if (eu or uk) and (o == "CA" or d == "CA"):
        out.append("• You can usually claim under one scheme, not both: pick the bigger payout.")
    if o == "US" or d == "US":
        out.append("**US flights:** there's no federal cash compensation for delays. You get an automatic cash "
                   "refund if the flight is 3h+ late (domestic) or 6h+ (international) and you decline the "
                   "rebooking. Check the airline's own commitments (meal vouchers, hotels for controllable "
                   "delays) on the DOT dashboard at flightrights.gov.")
    if not (eu or uk) and o not in ("CA", "US") and d not in ("CA", "US"):
        out.append("**No EU/UK/US/Canada rule clearly covers this route.** Ask the airline for its conditions of "
                   "carriage on delays; India's DGCA and many other regulators require meals, rebooking and refunds "
                   "for long delays.")
    out.append("• International trips also fall under the Montreal Convention: keep receipts, because you can "
               "claim proven extra costs (meals, hotel, new tickets) caused by the delay.")
    if not single_ticket:
        out.append("⚠️ Separate tickets: the second airline doesn't have to help you. Go to that airline's desk "
                   "quickly and ask politely for a free or discounted change.")
    return out


def desk_script(flight: str | None, connection: str | None, final_dest: str | None, regime: str,
                deadline: str | None = None) -> str:
    f = flight or "my flight"
    lines = [
        f"\"Hi, I was on {f} and I'm connecting through {label(connection)} to {label(final_dest)} "
        "on the same booking. Because of the delay I'm going to miss my connection.",
        f"Could you please rebook me on the next available flight to {label(final_dest)}, including partner airlines?",
    ]
    if regime in ("EU261", "UK261"):
        lines.append(f"Under {regime} I understand I'm entitled to meals while I wait and a hotel if I'm stuck overnight. "
                     "Could I have a meal voucher, and the delay reason in writing?")
    else:
        lines.append("Could you tell me what support you can give while I wait (meal voucher, hotel if overnight), "
                     "and put the delay reason in writing for me?")
    if deadline:
        lines.append(f"I'm an international student and I need to arrive by {deadline} for my university, "
                     "so an earlier option really matters to me.")
    else:
        lines.append("I'm an international student travelling on my own, so I'd be grateful for the earliest option.")
    lines.append("Thank you so much for your help.\"")
    return "\n".join(lines)


STUDENT_TIPS = [
    "Photograph the departure board and keep every boarding pass and receipt.",
    "Use the airline app to rebook while you queue: it's often faster than the desk.",
    "Don't accept a voucher instead of cash compensation unless you're sure you want it.",
    "If a new route sends you through another country, check you don't need a transit visa before you accept it.",
    "Tell your university's international office if you'll arrive late for check-in or orientation.",
]
