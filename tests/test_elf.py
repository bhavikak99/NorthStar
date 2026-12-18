"""Checks Rudolph against the team brief's "done when" list, with no Agentverse needed.

    python -m tests.test_elf      # expect "RESULT: 5/5 checks passed"
"""
import asyncio
import json

from uagents import Agent, Bureau, Context, Protocol
from uagents_core.contrib.protocols.chat import ChatAcknowledgement, ChatMessage, chat_protocol_spec

from agents import elf as elf_agent
from common.agents import AgentCaller
from common.chat import get_text, make_ack, parse_json

DISRUPTION = {"action": "disruption", "airline": "United", "flight": "UA 123", "from": "SFO", "to": "JFK",
              "connection_flight": "UA 456", "problem": "missed connection", "landed": "20:15",
              "connection_departs": "20:20", "international": False}
PREFLIGHT = {"action": "preflight", "date": "2026-12-20", "from": "SFO", "destination_country": "India",
             "visa": "F-1", "returning_to_us": True}

elf = elf_agent.build_agent(mailbox=False, port=None)
tester = Agent(name="elf_tester", seed="elf-local-tester-seed")
caller = AgentCaller()
proto = Protocol(spec=chat_protocol_spec)


@proto.on_message(ChatMessage)
async def on_chat(ctx: Context, sender: str, msg: ChatMessage):
    await ctx.send(sender, make_ack(msg))
    caller.resolve(sender, get_text(msg))


@proto.on_message(ChatAcknowledgement)
async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    pass


tester.include(proto)


@tester.on_event("startup")
async def start(ctx: Context):
    async def go():
        await asyncio.sleep(1)
        ok = []
        r = parse_json(await caller.call(ctx, elf.address, DISRUPTION))
        ok.append(bool(r) and {"rights", "rebooking", "claim_draft", "next_steps", "disclaimer"} <= r.keys())
        print("JSON disruption:", "PASS" if ok[-1] else "FAIL", json.dumps(r)[:200], flush=True)
        r = parse_json(await caller.call(ctx, elf.address, PREFLIGHT))
        ok.append(bool(r) and {"checklist", "packing", "warnings"} <= r.keys()
                  and all({"item", "why"} <= c.keys() for c in r["checklist"]))
        print("JSON preflight:", "PASS" if ok[-1] else "FAIL", flush=True)
        r = await caller.call(ctx, elf.address, "landed 8:15, connection was 8:20, United at ORD")
        ok.append("Claim email" in r)
        print("Human disruption:", "PASS" if ok[-1] else "FAIL", flush=True)
        r = await caller.call(ctx, elf.address, "I'm flying home to India Dec 20 from SFO, I'm on F-1. What do I need?")
        ok.append("Documents" in r)
        print("Human preflight:", "PASS" if ok[-1] else "FAIL", flush=True)
        r1 = await caller.call(ctx, elf.address, "Help, I missed my connection at ORD, landed 8:15, it left 8:20")
        r2 = await caller.call(ctx, elf.address, "American")
        ok.append("Which airline" in r1 and "American" in r2)
        print("One follow-up question:", "PASS" if ok[-1] else "FAIL", flush=True)
        print(f"RESULT: {sum(ok)}/{len(ok)} checks passed", flush=True)
    asyncio.create_task(go())


if __name__ == "__main__":
    bureau = Bureau()
    bureau.add(elf)
    bureau.add(tester)
    bureau.run()
