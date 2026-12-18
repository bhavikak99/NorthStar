# Jingle: unwritten local rules for international students

![domain:students](https://img.shields.io/badge/students-3D8BD3) ![tech:uagents](https://img.shields.io/badge/uAgents-0.27-green)

New to the US? Jingle gives you a heads-up before you walk in, using tips reported by other students. It covers stores (TJ Maxx counts your fitting-room items, Costco checks receipts), airports (re-checking bags at JFK and O'Hare), tipping, Secret Santa, host-family dinners, Christmas Day closures, campus and transit.

**Try:**
- Going to TJ Maxx tonight, anything I should know?
- Tip: at Trader Joe's they charge for bags, bring your own

Share a tip and Jingle warns the next student. Tips are labelled "reported by students".

Agents can send JSON: {"action":"ask","place":"JFK airport","question":"..."} or {"action":"report","place":"...","tip":"..."} and get JSON back.

Part of NorthStar ⭐. Speaks the ASI:One chat protocol.
