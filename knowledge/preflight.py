"""Pre-flight check for F-1 / J-1 students leaving and re-entering the US over winter break.

Checked Dec 18 2026 against university ISSS guidance (e.g. isss.utah.edu travel page), State Dept
2025 updates (interviews in country of nationality or residence; most renewals need an interview).
Always tell the student to confirm with their DSO.
"""
from .destinations import DEST

DEFAULT_PACKING = [
    "Passport, I-20/DS-2019, visa and enrollment letter in your carry-on, never in checked bags",
    "Digital copies of every document in your email or cloud storage",
    "Medicines in their original packaging, with a copy of the prescription",
    "Liquids in carry-on: 3.4 oz (100 ml) containers in one quart-size bag",
    "Phone charger and power bank (power banks go in your carry-on, never in checked bags)",
    "A warm layer for the plane and for arriving in December",
]


def preflight(req: dict) -> dict:
    visa = (req.get("visa") or "F-1").upper().replace(" ", "")
    form = "DS-2019" if visa.startswith("J") else "I-20"
    opt = bool(req.get("opt")) or "OPT" in visa
    returning = req.get("returning_to_us", True)
    country = req.get("destination_country")
    checklist = [
        {"item": "Passport valid at least 6 months beyond your return date",
         "why": "CBP expects 6 months' validity on re-entry (some countries are exempt, but 6 months is the safe rule). "
                "If your visa is in an old passport, carry both."},
        {"item": f"{form} with a DSO travel signature dated within the last 12 months" + (" (6 months on OPT)" if opt else ""),
         "why": "You need a valid travel signature to re-enter. International offices often close over the holidays, so get it signed before they close."},
        {"item": f"Valid {visa if visa in ('F-1', 'J-1') else 'F-1'} visa stamp for re-entry",
         "why": "An expired visa means getting a new one abroad before you can come back (see warnings)."},
        {"item": "Proof of enrollment for next term (enrollment verification letter or class schedule)",
         "why": "CBP officers may ask whether you are continuing your studies."},
        {"item": "Recent financial documents (bank statement or scholarship / funding letter)",
         "why": "These back up the funding shown on your " + form + " if you're asked."},
    ]
    if opt:
        checklist.append({"item": "EAD card plus a job offer or employment letter",
                          "why": "Students on OPT must show they're working or searching. Re-entry is up to the officer."})
    if not returning:
        checklist = [c for c in checklist if "travel signature" not in c["item"]]
    packing = list(DEFAULT_PACKING)
    if country in DEST:
        d = DEST[country]
        packing.append(f"Plug adapter for {country}: {d['power']}")
        packing.append(f"Some {d['currency']} cash for arrival, or a card without foreign transaction fees")
    else:
        packing.append("A plug adapter for your destination")
    warnings = [
        "If your visa stamp has expired, you'll need a new one abroad. Since 2025 most renewals need an in-person "
        "interview, and you generally have to apply in your country of nationality or residence. Book the appointment "
        "now: waits can be long, and you can't return until it's issued.",
        "Visa applications can be held for extra 'administrative processing' for weeks. Talk to your DSO before "
        "travelling if you're applying for a new visa.",
        "Check that your SEVIS record is active and your address is current with your school before you leave.",
        "Don't carry meat, fresh fruit or plants back into the US without declaring them. Declare all food on arrival.",
        "Entry is always the CBP officer's decision. Confirm your plans with your DSO.",
    ]
    if opt:
        warnings.insert(0, "Don't travel while your OPT application is still pending unless your DSO says it's OK.")
    return {"checklist": checklist, "packing": packing, "warnings": warnings,
            "disclaimer": "Guidance only. Confirm with your school's international office (DSO)."}
