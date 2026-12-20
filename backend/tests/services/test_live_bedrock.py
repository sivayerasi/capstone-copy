"""Live test. Calls the real Bedrock models once each. Costs a few cents. Needs an AWS login.

Run:  NUTRITION_LIVE=1 AWS_PROFILE=<your-sso-profile> .venv/bin/python -m pytest tests/services/test_live_bedrock.py
Skipped otherwise.
"""
import os

import pytest
from pydantic import BaseModel

from project_nutrition.services import BedrockClient, BedrockSettings

pytestmark = pytest.mark.skipif(os.environ.get("NUTRITION_LIVE") != "1", reason="set NUTRITION_LIVE=1 to call AWS")

SONNET = "us.anthropic.claude-sonnet-4-5-20250929-v1:0"
HAIKU = "us.anthropic.claude-haiku-4-5-20251001-v1:0"


class Pong(BaseModel):
    word: str


@pytest.fixture(scope="module")
def client():
    settings = BedrockSettings(region="us-east-1", planner_model_id=os.environ.get("BEDROCK_MODEL_PLANNER", SONNET),
                               fast_model_id=os.environ.get("BEDROCK_MODEL_FAST", HAIKU),
                               profile=os.environ.get("AWS_PROFILE"), max_tokens=200)
    return BedrockClient(settings)


@pytest.mark.parametrize("kind", ["planner", "fast"])
def test_each_model_answers_and_tokens_are_counted(client, kind):
    out = client.run(f"live_{kind}", kind, "Answer with one word.", "Reply with the word: pong", Pong)
    assert "pong" in out["word"].lower()
    rec = [r for r in client.usage.records if r.agent == f"live_{kind}"][0]
    assert rec.input_tokens > 0 and rec.output_tokens > 0
    assert rec.model_id == client.settings.model_id(kind)
