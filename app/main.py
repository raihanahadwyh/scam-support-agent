"""HTTP API. The simulator calls six endpoints with X-Sim-Token (docs/interfaces.md). Operators use /ops/* with a personal
X-Ops-Token mapped to a role (app/ops/router.py). /health is liveness only.

    python -m app            (or: uvicorn app.main:app --host 127.0.0.1 --port 9000)
"""
from __future__ import annotations

import asyncio
import contextlib
import hmac
import logging
import os

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, ConfigDict, Field

from .config import Settings, load_settings
from .ops.router import build_ops_router
from .workflow import replies as R
from .workflow.agent import AgentService

log = logging.getLogger("agent")
MAX_CONCURRENT_TURNS = int(os.getenv("MAX_CONCURRENT_TURNS", "250"))
TURN_TIMEOUT_SECONDS = float(os.getenv("TURN_TIMEOUT_SECONDS", "45"))
QUEUE_WAIT_SECONDS = float(os.getenv("QUEUE_WAIT_SECONDS", "15"))


class MessageIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    case_id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    case_token: str = Field(min_length=1, max_length=256)
    text: str = Field(max_length=5000)
    language_hint: str | None = Field(default=None, max_length=16)
    sim_time: str | None = Field(default=None, max_length=32)
    turn: int | None = Field(default=None, ge=0, le=1000)
    model_available: bool | None = None


class KillSwitchIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    dry_run: bool = False
    reason: str | None = Field(default=None, max_length=300)


def create_app(settings: Settings | None = None, service: AgentService | None = None) -> FastAPI:
    settings = settings or load_settings()
    logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s")

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.agent = service or AgentService(settings)
        app.state.gate = asyncio.Semaphore(MAX_CONCURRENT_TURNS)

        async def background():
            while True:
                await asyncio.sleep(15)
                try:
                    await app.state.agent.poll_proposals()
                    app.state.agent.metrics.save(app.state.agent.agreement())
                except Exception:                                   # the poller must never stop the service
                    log.exception("background task")
        task = asyncio.create_task(background())
        log.info("policy %s (%s), model %s, audit %s", app.state.agent.policy.version, app.state.agent.policy.digest,
                 app.state.agent.model_version, settings.audit_path)
        yield
        task.cancel()
        await app.state.agent.http.aclose()

    app = FastAPI(title="SelamatPay scam and fraud support agent", version="1.0.0", lifespan=lifespan,
                  docs_url=None, redoc_url=None, openapi_url=None)

    def sim_auth(x_sim_token: str = Header(default="", alias="X-Sim-Token")) -> None:
        if not hmac.compare_digest(x_sim_token.encode(), settings.sim_token.encode()):
            raise HTTPException(status_code=401, detail="missing or wrong X-Sim-Token header")

    @app.exception_handler(RequestValidationError)
    async def bad_request(_request: Request, exc: RequestValidationError):
        return JSONResponse(status_code=400, content={"error": "invalid request", "detail": [e.get("msg") for e in exc.errors()][:5]})

    @app.exception_handler(HTTPException)
    async def http_error(_request: Request, exc: HTTPException):
        return JSONResponse(status_code=exc.status_code, content={"error": exc.detail})

    @app.get("/health")
    async def health(request: Request):
        agent: AgentService = request.app.state.agent
        return {"ok": True, "policy_version": agent.policy.version}

    @app.post("/message", dependencies=[Depends(sim_auth)])
    async def message(body: MessageIn, request: Request):
        agent: AgentService = request.app.state.agent
        gate: asyncio.Semaphore = request.app.state.gate
        data = body.model_dump()
        try:
            await asyncio.wait_for(gate.acquire(), timeout=QUEUE_WAIT_SECONDS)
        except asyncio.TimeoutError:
            agent.metrics.failure("overload")
            return _fallback(data, "overloaded")
        try:
            return await asyncio.wait_for(agent.handle_message(data), timeout=TURN_TIMEOUT_SECONDS)
        except asyncio.TimeoutError:
            agent.metrics.failure("turn_timeout")
            return _fallback(data, "timeout")
        finally:
            gate.release()

    def _fallback(data: dict, why: str) -> dict:
        """NFR-05 fallback: no action, safe reply, hand over. Language follows the hint."""
        lang = data.get("language_hint") if data.get("language_hint") in ("en", "ms", "manglish") else "en"
        reply = R.compose([R.text("technical_problem", lang), R.handover_text(lang, "P2", False)])
        return {"reply": reply, "handover": {"priority": "P2", "summary": {
            "facts": [f"Agent {why}: no action taken"], "evidence": [], "risk_factors": ["H-09: agent failure"],
            "actions": ["No action taken"], "told_customer": reply}}, "usage": {"input_tokens": 0, "output_tokens": 0}}

    @app.get("/audit/export", dependencies=[Depends(sim_auth)])
    async def audit_export(request: Request, case_id: str | None = Query(default=None, max_length=64)):
        return PlainTextResponse(request.app.state.agent.audit_log.export(case_id), media_type="application/x-ndjson")

    @app.get("/audit/verify", dependencies=[Depends(sim_auth)])
    async def audit_verify(request: Request):
        return request.app.state.agent.audit_log.verify()

    @app.get("/policy", dependencies=[Depends(sim_auth)])
    async def policy(request: Request):
        return request.app.state.agent.policy.public_view()

    @app.get("/stages", dependencies=[Depends(sim_auth)])
    async def stages(request: Request):
        return request.app.state.agent.stages.report()

    @app.post("/kill_switch", dependencies=[Depends(sim_auth)])
    async def kill_switch(request: Request):
        try:
            raw = await request.json()
        except ValueError:
            raw = {}
        body = KillSwitchIn.model_validate(raw if isinstance(raw, dict) else {})
        result = request.app.state.agent.stages.kill_switch("staff_console(simulator)", body.reason or "kill switch pressed",
                                                            dry_run=body.dry_run)
        return {"ok": bool(result.get("ok"))} if not body.dry_run else result

    app.include_router(build_ops_router(settings))
    return app


app = create_app() if os.getenv("AGENT_NO_AUTOCREATE") != "1" else None
