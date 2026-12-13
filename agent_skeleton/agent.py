"""Kept for compatibility with the supplied skeleton: `python agent_skeleton/agent.py` starts the full agent
(app/ package, FastAPI) on AGENT_HOST:AGENT_PORT. The supplied service.py, tools.py, model.py and audit.py are kept
unchanged as reference; the implementation lives in app/ (see README)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from app.__main__ import main  # noqa: E402

if __name__ == "__main__":
    main()
