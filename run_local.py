"""Run NorthStar with stand-in agents on one laptop, no Agentverse needed.

    python run_local.py                      # runs the demo questions
    python run_local.py --ask "Going to TJ Maxx tonight, in Hindi"
    python run_local.py --kill translator    # starter translator is "offline": watch the failover
    python run_local.py --kill jingle,elf    # both helpers down: NorthStar answers on its own
    python run_local.py --real elf,jingle    # use the real Rudolph / Jingle instead of their mocks

Everything runs in one process (a uAgents "Bureau"), so messages never leave
the laptop. A fake "student" agent sends each question to NorthStar and
prints the answer and the trace.
"""

from __future__ import annotations

import argparse
import asyncio
import os

os.environ.setdefault("AGENT_TIMEOUT", "4")  # fail over fast in local tests

from uagents import Agent, Bureau, Context, Protocol  # noqa: E402
from uagents_core.contrib.protocols.chat import ChatAcknowledgement, ChatMessage, chat_protocol_spec  # noqa: E402

from agents import northstar  # noqa: E402
from agents.mocks import build_mock  # noqa: E402
from common.agents import AgentCaller  # noqa: E402
from common.chat import get_text, make_ack  # noqa: E402

DEMO_QUESTIONS = [
    "Going to TJ Maxx tonight, anything I should know? Tell me in Hindi.",
    "Tip: at Costco they check your receipt at the exit, it's normal",
    "My United flight landed at ORD at 8:15 and my connection was at 8:20. I missed it. What do I do?",
    "Flying home to India from SFO on Dec 20, what do I need?",
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ask", action="append", help="question to send (repeatable)")
    parser.add_argument("--kill", default="", help="comma list: jingle, elf, translator, weather, cocoa, kingmaker, redactor")
    parser.add_argument("--real", default="", help="comma list of our agents to run for real instead of mocks: elf, jingle")
    args = parser.parse_args()
    kill = {k.strip() for k in args.kill.split(",") if k.strip()}
    questions = args.ask or DEMO_QUESTIONS

    ns = northstar.build_agent(mailbox=False, port=None)
    real_early = {k.strip() for k in args.real.split(",") if k.strip()}
    if "jingle" in real_early:
        from agents import jingle as jingle_agent
        jingle = jingle_agent.build_agent(mailbox=False, port=None)
    else:
        jingle = build_mock("jingle", "jingle", dead="jingle" in kill)
    real = {k.strip() for k in args.real.split(",") if k.strip()}
    if "elf" in real:
        from agents import elf as elf_agent
        elf = elf_agent.build_agent(mailbox=False, port=None)
    else:
        elf = build_mock("elf", "elf", dead="elf" in kill)
    translator = build_mock("translator_a", "translator", dead="translator" in kill)
    translator_backup = build_mock("translator_b", "translator")
    weather = build_mock("weather", "weather", dead="weather" in kill)
    cocoa = build_mock("cocoa", "cocoa", dead="cocoa" in kill)
    kingmaker = build_mock("kingmaker", "kingmaker", dead="kingmaker" in kill)
    redactor = build_mock("redactor", "redactor", dead="redactor" in kill)

    northstar.slots.clear()
    northstar.slots.update({
        "jingle": [{"address": jingle.address, "name": "Jingle", "creator": "our team"}],
        "elf": [{"address": elf.address, "name": "Rudolph", "creator": "our team"}],
        "weather": [{"address": weather.address, "name": "Current Weather Data", "creator": "dbakhru (mock)"}],
        "redactor": [{"address": redactor.address, "name": "Need-to-Know Redactor", "creator": "nianniaw (mock)"}],
        "kingmaker": [{"address": kingmaker.address, "name": "Kingmaker Scout", "creator": "seller (mock)"}],
        "cocoa": [{"address": cocoa.address, "name": "Cocoa Critic", "creator": "tasos (mock)"}],
        "translator": [
            {"address": translator.address, "name": "Translator", "creator": "Creator A (mock)"},
            {"address": translator_backup.address, "name": "Translator backup", "creator": "Creator C (mock)"},
        ],
    })

    student = Agent(name="student", seed="northstar-local-student-seed")
    caller = AgentCaller()
    proto = Protocol(spec=chat_protocol_spec)

    @proto.on_message(ChatMessage)
    async def on_reply(ctx: Context, sender: str, msg: ChatMessage):
        await ctx.send(sender, make_ack(msg))
        caller.resolve(sender, get_text(msg))

    @proto.on_message(ChatAcknowledgement)
    async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
        pass

    student.include(proto)

    async def script(ctx: Context):
        await asyncio.sleep(1)
        for q in questions + ["trace"]:
            print("\n" + "=" * 78 + f"\nSTUDENT: {q}\n" + "-" * 78)
            try:
                answer = await caller.call(ctx, ns.address, q, timeout=60)
            except asyncio.TimeoutError:
                answer = "(no answer from NorthStar)"
            print(f"NORTHSTAR:\n{answer}")
        print("\nDone.")
        os._exit(0)

    @student.on_event("startup")
    async def start(ctx: Context):
        asyncio.create_task(script(ctx))

    bureau = Bureau(port=8010)
    for a in (ns, jingle, elf, translator, translator_backup, weather, cocoa, kingmaker, redactor, student):
        bureau.add(a)
    bureau.run()


if __name__ == "__main__":
    main()
