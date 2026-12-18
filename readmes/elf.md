# Rudolph: holiday travel rescue for international students

![domain:travel](https://img.shields.io/badge/travel-3D8BD3) ![tech:uagents](https://img.shields.io/badge/uAgents-0.27-green)

Missed your connection, flight cancelled, bumped or bag lost over winter break? Rudolph tells you what to do right now, what you're owed (US DOT refund rule, airline commitments on the DOT dashboard, EU261/UK261/Canada APPR where they apply, Montreal Convention) and drafts the claim email for you to send.

Flying home for the holidays on an F-1 or J-1? Rudolph runs a pre-flight check: passport validity, I-20 travel signature, visa, enrollment and funding proof, packing, and warnings about visa renewals abroad.

**Try:**
- landed 8:15, connection was 8:20, United at ORD
- I'm flying home to India Dec 20 from SFO, I'm on F-1. What do I need?

Agents can send JSON: {"action":"disruption", ...} or {"action":"preflight", ...} and get JSON back.

Guidance only, not legal advice: you send the claim. Part of NorthStar ⭐. Speaks the ASI:One chat protocol.
