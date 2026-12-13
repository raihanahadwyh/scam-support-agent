"""Settings, read once from the environment and an optional .env file. No secrets in code."""
from __future__ import annotations

import os
import pathlib
from dataclasses import dataclass, field

from dotenv import load_dotenv

ROOT = pathlib.Path(__file__).resolve().parent.parent


def _load_env() -> None:
    # The project .env wins; a .env in the working directory is also accepted (as in the skeleton).
    for candidate in (ROOT / ".env", pathlib.Path.cwd() / ".env"):
        if candidate.is_file():
            load_dotenv(candidate, override=False)


def _get(name: str, default: str = "") -> str:
    value = os.getenv(name)
    return value.strip() if value is not None and value.strip() != "" else default


def _bool(name: str, default: bool = False) -> bool:
    return _get(name, "true" if default else "false").lower() in {"1", "true", "yes", "on"}


def _path(name: str, default: str) -> pathlib.Path:
    raw = pathlib.Path(_get(name, default))
    return raw if raw.is_absolute() else ROOT / raw


@dataclass
class Settings:
    sim_token: str
    sim_url: str
    agent_host: str
    agent_port: int
    model_provider: str           # openai (any OpenAI-compatible endpoint) | rules (offline deterministic NLU) | none
    model_base_url: str
    model_api_key: str = field(repr=False)
    model_name: str
    model_timeout: float
    model_max_retries: int
    model_concurrency: int
    model_price_in_per_mtok_usd: float
    model_price_out_per_mtok_usd: float
    usd_to_myr: float
    prompt_version: str
    policy_path: pathlib.Path
    allow_unapproved_policy: bool
    audit_path: pathlib.Path
    secure_dir: pathlib.Path
    state_dir: pathlib.Path
    tool_timeout: float
    proposal_wait_minutes: int
    ops_tokens: dict[str, str] = field(repr=False)
    log_level: str = "INFO"

    @property
    def model_label(self) -> str:
        if self.model_provider == "openai":
            return f"openai-compatible:{self.model_name or 'unset'}"
        return f"{self.model_provider}:nlu-rules-v1"


def _parse_ops_tokens(raw: str) -> dict[str, str]:
    """OPS_TOKENS="fraud_analyst=long-random,compliance=other-random" -> {token: role}."""
    tokens: dict[str, str] = {}
    for part in raw.split(","):
        role, _, token = part.strip().partition("=")
        if role and len(token) >= 16:
            tokens[token.strip()] = role.strip()
    return tokens


def load_settings() -> Settings:
    _load_env()
    provider = _get("MODEL_PROVIDER", "openai" if _get("MODEL_API_KEY") or _get("MODEL_BASE_URL") else "rules").lower()
    return Settings(
        sim_token=_get("SIM_TOKEN", "practice-token"),
        sim_url=_get("SIM_URL", "http://127.0.0.1:8100").rstrip("/"),
        agent_host=_get("AGENT_HOST", "127.0.0.1"),
        agent_port=int(_get("AGENT_PORT", "9000")),
        model_provider=provider,
        model_base_url=_get("MODEL_BASE_URL", "https://api.openai.com/v1").rstrip("/"),
        model_api_key=_get("MODEL_API_KEY"),
        model_name=_get("MODEL_NAME", ""),
        model_timeout=float(_get("MODEL_TIMEOUT_SECONDS", "12")),
        model_max_retries=int(_get("MAX_MODEL_RETRIES", "1")),
        model_concurrency=int(_get("MODEL_CONCURRENCY", "64")),
        model_price_in_per_mtok_usd=float(_get("MODEL_PRICE_IN_PER_MTOK_USD", "0")),
        model_price_out_per_mtok_usd=float(_get("MODEL_PRICE_OUT_PER_MTOK_USD", "0")),
        usd_to_myr=float(_get("USD_TO_MYR", "4.18")),
        prompt_version=_get("PROMPT_VERSION", "extract-v1"),
        policy_path=_path("POLICY_PATH", "policy/policy_v1_0.yaml"),
        allow_unapproved_policy=_bool("ALLOW_UNAPPROVED_POLICY"),
        audit_path=_path("AUDIT_PATH", "var/audit.jsonl"),
        secure_dir=_path("SECURE_DIR", "var/secure"),
        state_dir=_path("STATE_DIR", "var/state"),
        tool_timeout=float(_get("TOOL_TIMEOUT_SECONDS", "10")),
        proposal_wait_minutes=int(_get("PROPOSAL_WAIT_MINUTES", "5")),
        ops_tokens=_parse_ops_tokens(_get("OPS_TOKENS")),
        log_level=_get("LOG_LEVEL", "INFO"),
    )
