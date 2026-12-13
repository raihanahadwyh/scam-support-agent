# Agent skeleton (supplied) - kept for compatibility

| File | Status |
| --- | --- |
| `agent.py` | Starts the full agent from `app/` (`python agent_skeleton/agent.py` = `python -m app`) |
| `verify_chain.py` | Implemented: same standalone checker as `../verify_chain.py` (exit 0 `OK`, exit 1 `BROKEN at record <n>`) |
| `service.py`, `tools.py`, `model.py`, `audit.py` | The supplied starting files, unchanged, kept for reference. Replaced by `app/main.py`, `app/sim/tools.py`, `app/llm/client.py` and `app/audit/chain.py` |
