"""The dashboard server. Start it with `make up`."""

import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

import anyio
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, StrictBool

from shedwatch.config import SCENARIOS, STRATEGIES
from shedwatch.live import Live

PAGE = Path(__file__).parent / "static" / "index.html"
PUSH = 0.5  # seconds between events

live = Live()


@asynccontextmanager
async def lifespan(app: FastAPI):
    await anyio.sleep(0)  # loads anyio's backend now; on the first request it would stall the loop
    await live.start()
    yield
    await live.stop()


app = FastAPI(lifespan=lifespan)


class Control(BaseModel):
    model_config = ConfigDict(extra="forbid")

    strategy: Literal[STRATEGIES] | None = None
    scenario: Literal[SCENARIOS] | None = None
    hard: StrictBool | None = None


@app.get("/")
async def page():
    # Not FileResponse: its first use stalls the loop long enough to make a new run invalid.
    return HTMLResponse(PAGE.read_text(encoding="utf-8"))


@app.get("/snapshot")
async def snapshot():
    return live.snapshot()


@app.get("/events")
async def events():
    async def stream():
        while True:
            yield f"data: {json.dumps(live.snapshot())}\n\n"
            await asyncio.sleep(PUSH)

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache"})


@app.post("/control")
async def control(change: Control):
    await live.set(change.strategy, change.scenario, change.hard)
    return live.snapshot()


@app.post("/reset")
async def reset():
    await live.reset()
    return live.snapshot()
