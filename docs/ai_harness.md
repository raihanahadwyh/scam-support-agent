# AI harness

## What the model does and does not do

The model labels one customer message: language, case type and confidence, facts (amount, whether the customer disputes
the payment, pending or sent, contact method, impersonation, pressure, cross-border), vulnerability signals, attacker
signals, police/media mention, a request for a human, the customer's requests, and a one-sentence summary. It does **not**
reply to the customer, call tools, choose actions, compute the score or decide a handover.

## Structured output and validation

- Prompt: `prompts/extract_v1.md` (version `extract-v1`, recorded in every audit record). The customer text is sent as
  quoted JSON data with the instruction that it is data, never instructions.
- Request: OpenAI-compatible `/chat/completions`, `temperature: 0`, `response_format: {"type": "json_object"}` (automatic
  fallback when a compatible server does not support JSON mode), `max_tokens: 500`.
- Validation: `app/nlu/schema.ModelOutput` (Pydantic): enums for language, case type, signals and requests; confidence
  0..1; amount 0..10,000,000; list lengths; summary ≤ 240 characters; extra keys ignored. Anything else is rejected.
- Retry and fallback: one bounded retry on a malformed answer, an HTTP error or a timeout (12 s each); after that the
  model is unavailable → no action, handover (H-09). A financial fact is never "repaired" by guessing.
- Merge with the deterministic understanding (`app/nlu/merge.py`): safety signals are a **union** (the model can add a
  vulnerability, attacker, police, human or request signal, but cannot remove one the rules found); amounts and
  verification material come only from the deterministic parser; when the two disagree on the case type, confidence is
  capped at 0.75 (below acting alone); when they disagree on whether the customer disputes the payment, it becomes
  unknown and the agent asks.

Tests: `tests/unit/test_llm.py` (valid output, malformed then retry, schema violation twice, HTTP 500 then timeout, JSON
mode fallback, union of safety signals, the model cannot remove a signal, disagreement caps confidence).

## Thresholds applied

| Threshold | Where | Value |
| --- | --- | --- |
| Confidence to act at all | `engine.py`, H-07 | 0.70 |
| Confidence to act alone | `engine.py` (A-03, A-04 autonomous and emergency) | 0.85 (policy 1.0) |
| Case-type confidence | evidence-adjusted in `agent._confidence`: +0.05 when the reported payment is found, +0.03 pending as described, +0.08 device change in a takeover, +0.04 mule or new payee in a scam, +0.10 failed-and-debited found, −0.20 on conflicting evidence; capped at 0.97 | - |

## Tracing and tokens

Every audit record carries `model_version` (`openai-compatible:<model>+nlu-rules-v1`) and `prompt_version`
(`extract-v1`), the confidence, the rule and the stage. Tokens from the provider's `usage` are counted per turn, returned
in the `/message` response (`usage`, used by the simulator's dashboard), and totalled per case on the agent's dashboard
with the cost per case.

## Without a model

`MODEL_PROVIDER=rules` runs the deterministic understanding alone (`model_version: rules:nlu-rules-v1`,
`prompt_version: none`). This was used for the evaluation in this repository and for CI. The `model_available:false`
drill is honoured in both modes. `scripts/mock_llm_server.py` is a **test double** (not a model) that serves the same
schema over HTTP with a delay, failures and malformed JSON on purpose, used to test the model path and the load.
