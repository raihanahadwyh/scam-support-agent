"""A TEST DOUBLE for an OpenAI-compatible /v1/chat/completions endpoint. It is not a language model.

It lets you exercise the whole model path (prompt, JSON validation, retries, token accounting, latency, outage) without
a paid key. It answers with the deterministic NLU's labels in the ModelOutput schema, after an optional delay, and can
fail a share of calls or return malformed JSON on purpose.

    python scripts/mock_llm_server.py --port 9100 --delay 0.8 --fail-rate 0.0 --malformed-rate 0.05
    # then in .env: MODEL_PROVIDER=openai  MODEL_BASE_URL=http://127.0.0.1:9100/v1  MODEL_NAME=mock-nlu  MODEL_API_KEY=mock
"""
import argparse
import asyncio
import json
import pathlib
import random
import sys

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from app.nlu.rules import understand  # noqa: E402

ARGS = argparse.Namespace(delay=0.8, fail_rate=0.0, malformed_rate=0.0)
app = FastAPI()


@app.post("/v1/chat/completions")
async def completions(request: Request):
    body = await request.json()
    await asyncio.sleep(ARGS.delay * random.uniform(0.6, 1.4))
    if random.random() < ARGS.fail_rate:
        return JSONResponse(status_code=503, content={"error": "mock outage"})
    user = json.loads(body["messages"][-1]["content"].split("\n", 1)[1])
    u = understand(user["customer_message"], user.get("language_so_far"), user.get("language_so_far"))
    out = {"language": u.language, "case_type": u.case_type, "case_confidence": u.confidence,
           "facts": {"claimed_amount_rm": float(u.claimed_amount) if u.claimed_amount else None,
                     "customer_disputes_payment": u.customer_disputes_payment, "pending_mentioned": u.pending_mentioned,
                     "money_already_sent": u.sent_mentioned, "contact_method": u.contact_method, "impersonation": u.impersonation,
                     "pressure": u.pressure, "cross_border": u.cross_border},
           "vulnerability": u.vulnerability, "attacker_signals": u.attacker, "mentions_authorities": u.mentions_authorities,
           "wants_human": u.wants_human, "disputes_agent": u.disputes_agent, "requests": u.requests,
           "summary": f"mock label: {u.case_type}"}
    content = json.dumps(out) if random.random() >= ARGS.malformed_rate else "Sure! Here is the JSON: {oops"
    prompt_tokens = sum(len(m["content"]) for m in body["messages"]) // 4
    return {"id": "mock", "object": "chat.completion", "model": body.get("model"),
            "choices": [{"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": prompt_tokens, "completion_tokens": len(content) // 4, "total_tokens": prompt_tokens + len(content) // 4}}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=9100)
    ap.add_argument("--delay", type=float, default=0.8)
    ap.add_argument("--fail-rate", type=float, default=0.0)
    ap.add_argument("--malformed-rate", type=float, default=0.0)
    a = ap.parse_args()
    ARGS.delay, ARGS.fail_rate, ARGS.malformed_rate = a.delay, a.fail_rate, a.malformed_rate
    uvicorn.run(app, host="127.0.0.1", port=a.port, log_level="warning")
