"""Live alternative flights for Rudolph, through AIsa (sponsor, https://aisa.one).

AIsa resells the Duffel flight search API under one key: the same AISA_API_KEY as the
backup LLM. One search costs about $0.02 (AIsa's published price, Dec 2026).
No key, slow network or an error -> returns [] and Rudolph answers without it.
Docs: https://aisa.one/docs/api-reference/duffel/post_duffel-flights-offer-requests-create
"""

from __future__ import annotations

import asyncio
import json
import os
import urllib.request
from datetime import date

URL = "https://api.aisa.one/apis/v1/duffel/flights/offer-requests/create?return_offers=true&supplier_timeout=10000"
TIMEOUT = float(os.getenv("FLIGHTS_TIMEOUT", "15"))
MAX_PRICE_USD = os.getenv("AISA_MAX_PRICE_USD", "0.05")


def flights_available() -> bool:
    return bool(os.getenv("AISA_API_KEY")) and os.getenv("LIVE_FLIGHTS", "1") != "0"


def _post(body: dict) -> dict:
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), method="POST", headers={
        "Authorization": f"Bearer {os.getenv('AISA_API_KEY')}",
        "Content-Type": "application/json",
        "Accept": "application/json",
        "X-AISA-Max-Price-USD": MAX_PRICE_USD,  # never pay more than this per search
    })
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return json.loads(resp.read().decode())


def _hhmm(ts: str) -> str:
    return ts[11:16] if ts and len(ts) >= 16 else ts or "?"


def summarize(payload: dict, limit: int = 3) -> list[dict]:
    """Turn a Duffel offer request into the earliest few options."""
    offers = (payload.get("data") or {}).get("offers") or []
    out = []
    for o in offers:
        segs = ((o.get("slices") or [{}])[0].get("segments")) or []
        if not segs:
            continue
        first, last = segs[0], segs[-1]
        carrier = (first.get("marketing_carrier") or {})
        out.append({
            "airline": carrier.get("name") or (o.get("owner") or {}).get("name", ""),
            "flight": f"{carrier.get('iata_code', '')}{first.get('marketing_carrier_flight_number', '')}",
            "from": (first.get("origin") or {}).get("iata_code", ""),
            "to": (last.get("destination") or {}).get("iata_code", ""),
            "departs": first.get("departing_at", ""),
            "arrives": last.get("arriving_at", ""),
            "stops": len(segs) - 1,
            "price": f"{o.get('total_amount', '')} {o.get('total_currency', '')}".strip(),
        })
    out.sort(key=lambda x: x["departs"])
    return out[:limit]


async def live_flights(origin: str, destination: str, day: str | None = None,
                       timeout: float = TIMEOUT) -> list[dict]:
    if not (flights_available() and origin and destination and origin != destination):
        return []
    body = {"data": {"slices": [{"origin": origin, "destination": destination,
                                 "departure_date": day or date.today().isoformat()}],
                     "passengers": [{"type": "adult"}], "cabin_class": "economy", "max_connections": 1}}
    try:
        payload = await asyncio.wait_for(asyncio.to_thread(_post, body), timeout=timeout)
        return summarize(payload)
    except Exception as exc:  # no key, quota, network, timeout: carry on without live options
        print(f"[flights] AIsa flight search failed: {exc!r}")
        return []


def flights_text(options: list[dict]) -> str:
    lines = [f"• {o['airline']} {o['flight']} {o['from']}→{o['to']}, departs {_hhmm(o['departs'])}, "
             f"arrives {_hhmm(o['arrives'])}{', nonstop' if o['stops'] == 0 else ', 1 stop'}"
             for o in options]
    return ("**Seats still on sale today (live, via AIsa flight search)**\n" + "\n".join(lines) +
            "\nShow these to the agent at the desk and ask to be moved onto one. Your airline rebooks you for free; "
            "the prices are only what a new ticket would cost.")
