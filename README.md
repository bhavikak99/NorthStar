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
| Elf | `agents/elf.py` | 8002 | Travel rescue (rights, rebooking, claim draft) + pre-flight check |

Addresses: _fill in_

## Run

```bash
pip install -r requirements.txt
cp .env.example .env          # fill in seeds + ASI1_API_KEY
python -m common.llm          # checks the ASI:One key works
python run_local.py           # NorthStar + stand-in agents, demo questions, no internet needed
python run_local.py --kill translator   # failover demo
python -m agents.northstar    # the real agent: open the Inspector link, Connect, Mailbox
```

How NorthStar works, in plain words: [docs/NORTHSTAR_EXPLAINED.md](docs/NORTHSTAR_EXPLAINED.md).

## Agent-to-agent contracts

Requests are JSON inside a Chat Protocol `TextContent`; replies to JSON are JSON.
Plain text means a human in ASI:One. See the team brief for the full contracts.

## Credits

Bought from the marketplace: _fill in (agent, creator)_.
Team: Ishanvi, Bhavika, Pearl.
