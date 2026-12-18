# NorthStar, explained in plain words

NorthStar is the one agent a student talks to in ASI:One. It doesn't know much
itself. Its job is to **understand the question, ask the right teammates,
and put their answers together**, like a front desk.

```
Student (ASI:One)
      │  "Going to TJ Maxx tonight, tell me in Hindi"
      ▼
  NorthStar ──1. understand──► intent = ask_place, place = TJ Maxx, language = hi
      │
      ├──2. gather──► Jingle  {"action":"ask","place":"TJ Maxx"}  → tips JSON
      │               Rudolph     (only for travel problems / pre-flight)
      │               bought travel agent (optional)
      │
      ├──3. compose──► one friendly answer (LLM, or a template if the LLM is down)
      ├──4. translate─► bought translator → backup translator → our own LLM
      └──5. credits───► "Credits: NorthStar, Jingle (our team); Translator by <creator>"
```

## The files, one line each

| File | What it does |
|---|---|
| `agents/northstar.py` | The orchestrator. The 5 steps above live here as 5 functions. |
| `common/chat.py` | Builds and reads Chat Protocol messages (the "envelope" all Fetch.ai agents use). |
| `common/llm.py` | `ask()` calls the ASI:One AI. If anything goes wrong it returns a fallback instead of crashing. |
| `common/agents.py` | `call_role()` sends a message to an agent and waits for its reply, trying backups on timeout. Writes the trace. |
| `slots.json` | Which agent fills which role: starter first, then backups. Swapping a bought agent = editing one address. |
| `agents/mocks.py` | Fake Jingle, Rudolph and translator so we can test before the real ones exist. |
| `run_local.py` | Runs NorthStar + the fakes on one laptop and asks the demo questions. |

## The 5 steps in more detail

**1. Understand.** NorthStar asks the LLM to turn the message into fields:
intent (`report_tip`, `ask_place`, `travel_problem`, `preflight`, `general`),
place, flight times, language. If the LLM is down, keyword rules do the same
job (e.g. "missed", "connection" means travel problem; "Tip:" means a report;
"in Hindi" means language `hi`).

**2. Gather.** Based on the intent, NorthStar sends JSON to the helpers.
A travel problem goes to **Rudolph and Jingle at the same time** (Rudolph for rights
and the claim, Jingle for tips about that airport). Each call waits at most
15 seconds (`AGENT_TIMEOUT`). If the starter agent doesn't answer, it tries
the next one in `slots.json`.

**3. Compose.** The LLM writes one answer from the helpers' JSON, with rules:
label crowd tips "reported by students", never invent rights, the student
sends the claim. The claim email is kept word for word. If the LLM is down,
a plain template formats the JSON instead, so the demo still works.

**4. Translate.** If the language isn't English, the answer goes to the bought
translator. If it's offline, the backup translator; if that's offline too,
our own LLM translates. This is the failover moment for the demo.

**5. Credits.** Every agent that actually answered is named, with its creator.

## The one tricky bit: waiting for a reply

Fetch.ai agents don't "call and wait"; they send a message and a handler runs
when a reply arrives. So NorthStar keeps a waiting slot (a Future) for each
agent it called. When a message arrives:

- **from an agent we're waiting on** → fill the slot, the waiting code wakes up;
- **from one of our agents, but late** → ignore it (prevents agents looping);
- **from anyone else** → it's a student: start the 5 steps **in the background**.

The "in the background" part matters: an agent reads one message at a time,
so if NorthStar waited inside the handler, it could never read the reply it
is waiting for.

## Demo questions and what NorthStar should answer

With the real Jingle and Rudolph, the wording will differ, but the shape is this.

**1. The TJ Maxx story (Jingle + bought translator)**
> Going to TJ Maxx tonight, anything I should know? Tell me in Hindi.

Answer, in Hindi: staff count the items you take into the fitting room and
give you a numbered tag; it's routine, not suspicion. Labeled "reported by
students".
`Credits: NorthStar, Jingle (our team); Translator by <creator A>`

**2. Live tip report (shows the crowd learning)**
> Tip: at Costco they check your receipt at the exit, it's normal

Answer: "Thanks! I saved your tip for Costco: ... The next student who asks
will get the heads up." Then ask "Going to Costco, anything I should know?"
and the new tip comes back.

**3. Stranded (Rudolph + Jingle in parallel)**
> My United flight landed at ORD at 8:15 and my connection was at 8:20. I missed it. What do I do?

Answer: what to ask United for (free rebooking, meal and hotel vouchers if
overnight, refund if you don't travel), rebooking tips (use the app first),
a ready claim email, plus an O'Hare tip from students (re-check bags after
customs). Ends with "guidance only; you send the claim".
`Credits: NorthStar, Rudolph, Jingle (our team)`

**4. Pre-flight check (Rudolph + Jingle)**
> Flying home to India from SFO on Dec 20, what do I need?

Answer: passport valid 6+ months, I-20 travel signature within 12 months,
valid F-1 visa stamp, documents in carry-on, plus an SFO tip.

**5. The failover moment**
Stop the bought translator, then ask question 1 again, then type `trace`:
```
1. intent=ask_place place=TJ Maxx language=hi
2. Jingle by our team answered in 0.4s
3. Translator by <creator A> did not answer in 15s
4. switched to backup Translator backup by <creator C>, answered 15.2s after the first try
```
Tip for the live demo: set `AGENT_TIMEOUT=5` so the switch takes 5 seconds,
not 15. Set `DEMO_MODE=1` to show the trace under every answer.

## Questions judges might ask

- *What if an agent goes offline?* Backup from `slots.json`, then our own LLM. Show the trace.
- *What if the AI is down?* Keyword rules + templates still answer from the agents' data.
- *Are the rights real?* Rudolph gives guidance only and a human sends the claim; tips are labeled "reported by students".
- *How do you swap a bought agent?* Edit one address in `slots.json`.
