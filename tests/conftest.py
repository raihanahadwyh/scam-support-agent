import os
import pathlib
import sys

import httpx
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("AGENT_NO_AUTOCREATE", "1")

from app.config import load_settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.workflow.agent import AgentService  # noqa: E402
from tests.fakesim import ANSWERS, OTP, FakeWorld  # noqa: E402

SIM_TOKEN = "test-sim-token-0123456789"
OPS = {"fraud_analyst": "fraud-analyst-token-000001", "chief_compliance_officer": "cco-token-0000000000002",
       "compliance": "compliance-token-00000003", "operations_manager": "ops-manager-token-000004"}


@pytest.fixture
def settings(tmp_path, monkeypatch):
    for k in ("MODEL_API_KEY", "MODEL_BASE_URL", "POLICY_PATH", "ALLOW_UNAPPROVED_POLICY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("SIM_TOKEN", SIM_TOKEN)
    monkeypatch.setenv("MODEL_PROVIDER", "rules")
    monkeypatch.setenv("AUDIT_PATH", str(tmp_path / "audit.jsonl"))
    monkeypatch.setenv("SECURE_DIR", str(tmp_path / "secure"))
    monkeypatch.setenv("STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("OPS_TOKENS", ",".join(f"{r}={t}" for r, t in OPS.items()))
    monkeypatch.setenv("ENABLE_DRILLS", "true")
    s = load_settings()
    s.sim_token = SIM_TOKEN
    s.model_provider = "rules"
    return s


@pytest.fixture
def world():
    return FakeWorld()


@pytest.fixture
def agent(settings, world):
    return AgentService(settings, http=httpx.AsyncClient(), tools_factory=world.tools)


@pytest.fixture
async def client(settings, agent):
    app = create_app(settings, service=agent)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://agent") as c:
            c.headers["X-Sim-Token"] = SIM_TOKEN
            yield c


class Chat:
    """Drives one conversation through POST /message."""

    def __init__(self, client, case_id="C1", hint="en", sim_time="2026-12-07T22:00"):
        self.client, self.case_id, self.hint, self.sim_time, self.turn = client, case_id, hint, sim_time, 0
        self.last = None

    async def say(self, text, **extra):
        self.turn += 1
        body = {"case_id": self.case_id, "case_token": "tok-" + self.case_id, "language_hint": self.hint, "text": text,
                "sim_time": self.sim_time, "turn": self.turn, **extra}
        r = await self.client.post("/message", json=body)
        assert r.status_code == 200, r.text
        self.last = r.json()
        return self.last

    @staticmethod
    def verification(lang="en"):
        if lang == "ms":
            return (f"Kod dia {OTP}. jumlah transaksi terakhir: RM{ANSWERS['last_amount']}; emel: {ANSWERS['email']}; "
                    f"dibuka: {ANSWERS['open_month']}; penerima terakhir: {ANSWERS['last_payee']}.")
        return (f"The code is {OTP}. last transaction amount: RM{ANSWERS['last_amount']}; email: {ANSWERS['email']}; "
                f"opened: {ANSWERS['open_month']}; last payee: {ANSWERS['last_payee']}.")


@pytest.fixture
def chat(client):
    def make(**kw):
        return Chat(client, **kw)
    return make
