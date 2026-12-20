import json

import pytest
from botocore.exceptions import ClientError
from pydantic import BaseModel

from project_nutrition.orchestrator import StageFailed, produce_valid
from project_nutrition.schemas import MealPlannerOutput
from project_nutrition.services import (
    BedrockClient, BedrockSettings, BedrockThrottled, PrivacyError, UsageTracker, is_throttling)


class Pong(BaseModel):
    word: str


class FakeMetrics:
    def __init__(self, i, o):
        self.accumulated_usage = {"inputTokens": i, "outputTokens": o, "totalTokens": i + o}


class FakeResult:
    def __init__(self, output, i=100, o=20):
        self.structured_output = output
        self.metrics = FakeMetrics(i, o)


class ModelThrottledException(Exception):
    """Same name as the Strands error."""


def throttled_client_error():
    return ClientError({"Error": {"Code": "ThrottlingException", "Message": "Too many requests"}}, "Converse")


class FakeAgent:
    """Answers from a list of outcomes: an exception is raised, anything else is returned."""

    def __init__(self, outcomes, calls):
        self.outcomes, self.calls = outcomes, calls

    def __call__(self, prompt, structured_output_model=None):
        self.calls.append((prompt, structured_output_model))
        outcome = self.outcomes[min(len(self.calls), len(self.outcomes)) - 1]
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


@pytest.fixture
def settings():
    return BedrockSettings(region="us-east-1", planner_model_id="sonnet-id", fast_model_id="haiku-id")


def make_client(settings, outcomes, **kw):
    calls, sleeps, made = [], [], []

    def model_factory(kind):
        made.append(kind)
        return f"model-{kind}"

    seen_models = []

    def agent_factory(model, system_prompt):
        seen_models.append((model, system_prompt))
        return FakeAgent(outcomes, calls)

    client = BedrockClient(settings, model_factory=model_factory, agent_factory=agent_factory,
                           sleep=sleeps.append, jitter=lambda: 0, **kw)
    return client, calls, sleeps, made, seen_models


# ---------------------------------------------------------------- normal use
def test_run_returns_a_dictionary_and_records_tokens(settings):
    client, calls, _, _, _ = make_client(settings, [FakeResult(Pong(word="pong"), 120, 8)])
    assert client.run("pinger", "fast", "Be brief.", "Say pong", Pong) == {"word": "pong"}
    assert calls == [("Say pong", Pong)]
    rec = client.usage.records[0]
    assert (rec.agent, rec.kind, rec.model_id, rec.input_tokens, rec.output_tokens) == ("pinger", "fast", "haiku-id", 120, 8)


def test_kind_picks_the_model_and_models_are_built_once(settings):
    client, _, _, made, seen = make_client(settings, [FakeResult(Pong(word="a"))])
    client.run("a", "planner", "s", "p", Pong)
    client.run("a", "planner", "s", "p", Pong)
    client.run("b", "fast", "s", "p", Pong)
    assert made == ["planner", "fast"]
    assert [m for m, _ in seen] == ["model-planner", "model-planner", "model-fast"]


def test_unknown_kind_is_a_clear_error(settings):
    client, *_ = make_client(settings, [FakeResult(Pong(word="a"))])
    with pytest.raises(Exception, match="Unknown model kind"):
        client.run("a", "giant", "s", "p", Pong)


def test_a_shared_usage_tracker_collects_from_several_clients(settings):
    shared = UsageTracker()
    for _ in range(2):
        c, *_ = make_client(settings, [FakeResult(Pong(word="a"), 10, 5)])
        c.usage = shared
        c.run("a", "fast", "s", "p", Pong)
    assert shared.totals() == {"calls": 2, "input_tokens": 20, "output_tokens": 10}


def test_missing_usage_is_recorded_as_zero_not_a_crash(settings):
    class Bare:
        structured_output = Pong(word="x")
    client, *_ = make_client(settings, [Bare()])
    assert client.run("a", "fast", "s", "p", Pong) == {"word": "x"}
    assert client.usage.totals()["input_tokens"] == 0


def test_no_structured_output_is_an_error(settings):
    client, *_ = make_client(settings, [FakeResult(None)])
    with pytest.raises(ValueError, match="no structured output"):
        client.run("a", "fast", "s", "p", Pong)


# ---------------------------------------------------------------- privacy
@pytest.mark.parametrize("where", ["system", "prompt"])
def test_email_in_a_prompt_stops_the_call(settings, where):
    client, calls, _, made, _ = make_client(settings, [FakeResult(Pong(word="a"))])
    system, prompt = ("Contact me at x@y.com", "hi") if where == "system" else ("be brief", "mail x@y.com")
    with pytest.raises(PrivacyError):
        client.run("a", "fast", system, prompt, Pong)
    assert calls == [] and made == []  # nothing was sent and no model was even built


# ---------------------------------------------------------------- throttling
def test_throttling_is_retried_with_growing_waits(settings):
    client, calls, sleeps, _, _ = make_client(
        settings, [throttled_client_error(), ModelThrottledException("slow down"), FakeResult(Pong(word="ok"))])
    assert client.run("a", "fast", "s", "p", Pong) == {"word": "ok"}
    assert len(calls) == 3 and sleeps == [5.0, 10.0]
    assert client.usage.totals()["calls"] == 1  # failed attempts used no tokens


def test_waits_are_capped(settings):
    client, _, sleeps, _, _ = make_client(settings, [throttled_client_error()] * 5 + [FakeResult(Pong(word="ok"))],
                                          max_attempts=6, base_delay=8, max_delay=20)
    client.run("a", "fast", "s", "p", Pong)
    assert sleeps == [8, 16, 20, 20, 20]


def test_gives_up_after_the_last_attempt(settings):
    client, calls, sleeps, _, _ = make_client(settings, [throttled_client_error()])
    with pytest.raises(BedrockThrottled, match="too busy"):
        client.run("a", "fast", "s", "p", Pong)
    assert len(calls) == 5 and len(sleeps) == 4  # no wait after the last attempt
    assert client.usage.totals()["calls"] == 0


def test_other_errors_are_not_retried(settings):
    client, calls, sleeps, _, _ = make_client(settings, [ValueError("bad request")])
    with pytest.raises(ValueError, match="bad request"):
        client.run("a", "fast", "s", "p", Pong)
    assert len(calls) == 1 and sleeps == []


def test_access_denied_is_not_retried(settings):
    err = ClientError({"Error": {"Code": "AccessDeniedException", "Message": "no"}}, "Converse")
    client, calls, *_ = make_client(settings, [err])
    with pytest.raises(ClientError):
        client.run("a", "fast", "s", "p", Pong)
    assert len(calls) == 1


def test_is_throttling_sees_through_wrapped_errors():
    try:
        try:
            raise throttled_client_error()
        except ClientError as inner:
            raise RuntimeError("model failed") from inner
    except RuntimeError as outer:
        assert is_throttling(outer)
    assert not is_throttling(RuntimeError("something else"))
    assert not is_throttling(ValueError("x"))


# ---------------------------------------------------------------- with the safety workflow
def plan_output():
    return MealPlannerOutput.model_validate({"meals": [
        {"day": 1, "slot": "lunch", "name": "Lemon Rice", "key_ingredients": ["rice", "lemon"], "est_cost_inr": 60}]})


def test_producer_works_with_produce_valid(settings):
    client, calls, *_ = make_client(settings, [FakeResult(plan_output())])
    feedback_seen = []

    def build_prompt(feedback):
        feedback_seen.append(feedback)
        return "Plan for a family of 4"

    produce = client.producer("meal_planner", "planner", "You plan meals.", build_prompt, MealPlannerOutput)
    out = produce_valid("meal_planner", produce, MealPlannerOutput, log=[])
    assert out.meals[0].name == "Lemon Rice" and feedback_seen == [None]


def test_a_failing_model_call_is_retried_by_produce_valid(settings):
    client, calls, *_ = make_client(settings, [ValueError("model glitch"), FakeResult(plan_output())])
    produce = client.producer("meal_planner", "planner", "s", lambda fb: "prompt" if not fb else f"fix: {fb}", MealPlannerOutput)
    out = produce_valid("meal_planner", produce, MealPlannerOutput, log=[])
    assert out.meals and len(calls) == 2
    assert calls[1][0].startswith("fix: ")  # the second prompt carries the problem


def test_busy_bedrock_ends_as_a_stage_failure(settings):
    client, *_ = make_client(settings, [throttled_client_error()])
    produce = client.producer("meal_planner", "planner", "s", lambda fb: "p", MealPlannerOutput)
    with pytest.raises(StageFailed):
        produce_valid("meal_planner", produce, MealPlannerOutput, log=[])


def test_an_email_in_the_models_reply_is_an_error_and_is_recorded_without_the_output(settings):
    class Mail(BaseModel):
        word: str

    client, calls, *_ = make_client(settings, [FakeResult(Mail(word="call me at x@y.com"))])
    with client.record_calls() as records:
        with pytest.raises(PrivacyError) as exc:
            client.run("a", "fast", "s", "p", Mail)
    assert "x@y.com" not in str(exc.value)
    assert records[0].output is None and "email address" in records[0].error and "x@y.com" not in records[0].error
    assert client.usage.totals()["calls"] == 1          # the call happened and used tokens, so it is counted
