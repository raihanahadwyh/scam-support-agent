"""python -m app  -> runs the agent with uvicorn on AGENT_HOST:AGENT_PORT."""
import uvicorn

from .config import load_settings


def main() -> None:
    s = load_settings()
    uvicorn.run("app.main:app", host=s.agent_host, port=s.agent_port, log_level=s.log_level.lower(), access_log=False,
                timeout_keep_alive=30, backlog=2048)


if __name__ == "__main__":
    main()
