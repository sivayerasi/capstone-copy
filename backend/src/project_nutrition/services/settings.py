"""Settings for the Bedrock client. Read from environment variables, never from code (NFR-SEC-03).

AWS_REGION               default us-east-1 (ADR-0012)
BEDROCK_MODEL_PLANNER    required. Model for the Meal Planner (Sonnet, ADR-0004)
BEDROCK_MODEL_FAST       required. Model for the Ingredient and Recipe agents (Haiku, ADR-0004)
AWS_PROFILE              optional. Local development only. In Lambda the function role is used.
BEDROCK_TEMPERATURE      optional, default 0.3
BEDROCK_MAX_TOKENS       optional, default 16000
"""
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Optional

KINDS = ("planner", "fast")


class ConfigError(ValueError):
    """A setting is missing or invalid. The message names the setting."""


@dataclass(frozen=True)
class BedrockSettings:
    region: str
    planner_model_id: str
    fast_model_id: str
    profile: Optional[str] = None
    temperature: float = 0.3
    max_tokens: int = 16000

    def model_id(self, kind: str) -> str:
        if kind == "planner":
            return self.planner_model_id
        if kind == "fast":
            return self.fast_model_id
        raise ConfigError(f"Unknown model kind '{kind}'. Use one of: {', '.join(KINDS)}.")

    @classmethod
    def from_env(cls, env: Optional[Mapping[str, str]] = None) -> "BedrockSettings":
        env = os.environ if env is None else env
        missing = [name for name in ("BEDROCK_MODEL_PLANNER", "BEDROCK_MODEL_FAST") if not env.get(name, "").strip()]
        if missing:
            raise ConfigError("Missing settings: " + ", ".join(missing) + ". Copy .env.example to .env and fill them in.")
        try:
            temperature = float(env.get("BEDROCK_TEMPERATURE", "0.3"))
        except ValueError:
            raise ConfigError("BEDROCK_TEMPERATURE must be a number.") from None
        try:
            max_tokens = int(env.get("BEDROCK_MAX_TOKENS", "16000"))
        except ValueError:
            raise ConfigError("BEDROCK_MAX_TOKENS must be a whole number.") from None
        if not 0 <= temperature <= 1:
            raise ConfigError("BEDROCK_TEMPERATURE must be between 0 and 1.")
        if max_tokens < 1:
            raise ConfigError("BEDROCK_MAX_TOKENS must be at least 1.")
        return cls(
            region=env.get("AWS_REGION", "").strip() or "us-east-1",
            planner_model_id=env["BEDROCK_MODEL_PLANNER"].strip(),
            fast_model_id=env["BEDROCK_MODEL_FAST"].strip(),
            profile=env.get("AWS_PROFILE", "").strip() or None,
            temperature=temperature,
            max_tokens=max_tokens,
        )


def load_env_file(path, environ: Optional[dict] = None) -> dict:
    """Load KEY=VALUE lines from a .env file for local development. Existing variables are not replaced.

    Returns the variables that were set. A missing file is not an error.
    """
    environ = os.environ if environ is None else environ
    path = Path(path)
    loaded = {}
    if not path.is_file():
        return loaded
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export "):]
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip("'\"")
        if key and key not in environ:
            environ[key] = value
            loaded[key] = value
    return loaded
