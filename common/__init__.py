import asyncio as _asyncio
try:
    _asyncio.get_event_loop_policy().get_event_loop()
except RuntimeError:
    _asyncio.set_event_loop(_asyncio.new_event_loop())
