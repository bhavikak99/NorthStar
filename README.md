# NorthStar

**From the airport to the fitting room, NorthStar knows the rules nobody told you.**

NorthStar guides international students through their first American holiday
season: unwritten local rules (stores, airports, tipping, holiday dinners) and
help when holiday travel breaks (missed connections, cancellations, pre-flight
checks). Built at AgentVerse Winterhack, Dec 18 2026. Track: Agent-to-Agent Communication.

## Agents (Fetch.ai uAgents, Agent Chat Protocol, mailbox)

| Agent | File | Port | Job |
|---|---|---|---|
| NorthStar | `agents/northstar.py` | 8000 | Orchestrator students talk to in ASI:One |
| Jingle | `agents/jingle.py` | 8001 | Local norms + crowd-sourced student tips |
| Rudolph | `agents/elf.py` | 8002 | Travel rescue (rights, rebooking, claim draft) + pre-flight check |

Addresses: _fill in_

## Run

```bash
pip install -r requirements.txt
cp .env.example .env          # fill in seeds + ASI1_API_KEY
python -m common.llm          # checks the ASI:One key works
python run_local.py           # NorthStar + stand-in agents, demo questions, no internet needed
python run_local.py --kill translator   # failover demo
python -m agents.northstar    # the real agent: open the Inspector link, Connect, Mailbox
python -m agents.elf          # Rudolph for real (ELF_SEED in .env); same Inspector -> Connect -> Mailbox
python -m agents.jingle       # Jingle for real (JINGLE_SEED in .env); Inspector -> Connect -> Mailbox
python run_local.py --real elf,jingle   # NorthStar with the real Rudolph and Jingle instead of mocks
python -m tests.test_elf      # Rudolph's "done when" checks: expect 5/5
```

How NorthStar works, in plain words: [docs/NORTHSTAR_EXPLAINED.md](docs/NORTHSTAR_EXPLAINED.md).

## Agent-to-agent contracts

Requests are JSON inside a Chat Protocol `TextContent`; replies to JSON are JSON.
Plain text means a human in ASI:One. See the team brief for the full contracts.

## Jingle (heads up): how tips work

- Tips live in `data/tips.json`: 26 seed tips from our team (stores, airports, restaurants, holidays, campus, transit) plus everything students report live.
- `ask` matches the place by alias (e.g. "Marshalls" goes to TJ Maxx, "O'Hare" to ORD airport). It returns the top 5 tips by number of reports, and for an airport it adds general US airport tips. If nothing matches, it gives an LLM heads-up marked "general advice, not student reported". Without an LLM, it says honestly that there are no tips yet.
- `report` cleans the tip (with the LLM if a key is set) and picks a category. If a tip says the same thing about the same place, it adds one to `reports` instead of creating a duplicate.

## Rudolph (rescue): what's behind the answers

Rudolph answers from its own rules (`knowledge/`), so it's instant and works without the LLM. The LLM is only used to read messy free text.
- US: cash refund if the airline cancels or delays you 3h+ domestic / 6h+ international and you decline the alternative ([DOT, 14 CFR 260](https://www.transportation.gov/briefing-room/what-airline-passengers-need-know-about-dots-automatic-refund-rule)). No federal cash compensation for delays. Meals and hotel depend on each airline's own commitments ([DOT dashboard](https://www.transportation.gov/airconsumer/airline-customer-service-dashboard)).
- EU261 / UK261 / Canada APPR only where they apply, plus the Montreal Convention on international trips.
- F-1 pre-flight: passport valid 6 months past return, I-20 travel signature within 12 months (6 on OPT), visa renewals abroad (2025 rules: apply in your country of nationality or residence, most renewals need an interview).
- Rudolph never invents flight numbers or rights. The claim email keeps [brackets] for the student to fill in. Free-text users get asked once for their airline if it's missing.
- Extra JSON keys in disruption replies: `problem_type`, `minutes_to_connect`. Optional request keys: `final_destination`, `date`, `single_ticket`, `opt`.

## Credits

**Team**
- NorthStar (orchestrator): Bhavika
- Jingle (heads-up tips): Ishanvi
- Rudolph (travel rescue): Pearl

**Bought from the Crewbase marketplace**
- Current Weather Data by dbakhru: live airport weather (METAR)
- Need-to-Know Redactor by nianniaw: strips passport numbers, phones and emails before anything is shared
- Cocoa Critic by AVemmos
- Kingmaker Scout by jermainedizzle

**Sponsors we built on**
- Fetch.ai: uAgents, Agentverse, ASI:One (every agent, and the main LLM)
- Runware: Rudolph reads stressed travellers' messages with Runware's AI first (`RUNWARE_API_KEY`)
- AIsa: backup LLM for all agents if ASI:One is down (`AISA_API_KEY`)
- AdaL: demo video
