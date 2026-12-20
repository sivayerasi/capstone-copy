import json
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from project_nutrition.orchestrator import PipelineFailed, run_pipeline
from project_nutrition.orchestrator.run_log import (
    RETENTION_DAYS, FileRunLogWriter, MemoryRunLogWriter, build_run_log, new_job_id)
from project_nutrition.orchestrator.safety_workflow import Event
from project_nutrition.services import BedrockClient, BedrockSettings, CallRecord
from tests.fakes import PipelineFake, default_planner, default_recipe, raises


@pytest.fixture
def spike(profiles):
    return profiles["south_veg_nut_allergy"]


def call(agent="meal_planner", started=100.0, output=None, error=None, **kw):
    base = dict(agent=agent, kind="planner", model_id="sonnet", system_sha="abc123def456", prompt="Plan the week.",
                output={"meals": []} if output is None and error is None else output, error=error, input_tokens=900,
                output_tokens=2300, started=started, milliseconds=21000, attempts=1)
    base.update(kw)
    return CallRecord(**base)


def has_float(value):
    if isinstance(value, float):
        return True
    if isinstance(value, dict):
        return any(has_float(v) for v in value.values())
    if isinstance(value, (list, tuple)):
        return any(has_float(v) for v in value)
    return False


# ---------------------------------------------------------------- build_run_log
def test_items_are_numbered_in_time_order_with_the_summary_last():
    events = [Event("meal_planner", "checked", 0, "28 checked, 1 not safe", at=105.0),
              Event("meal_planner", "fix_requested", 1, "Day 4 lunch: nuts", at=106.0)]
    items = build_run_log("job1", [call(started=100.0), call("meal_planner_fix", started=106.5)], events,
                          status="complete", started=99.0, finished=110.0,
                          usage={"totals": {"calls": 2, "input_tokens": 1800, "output_tokens": 4600}, "cost_usd": 0.0123})
    assert [i["seq"] for i in items] == ["0001", "0002", "0003", "0004", "0005"]
    assert [i["kind"] for i in items] == ["model_call", "event", "event", "model_call", "summary"]
    assert all(i["job_id"] == "job1" for i in items)
    assert items[-1]["status"] == "complete" and items[-1]["calls"] == 2 and items[-1]["cost_usd_micro"] == 12300
    assert items[-1]["input_tokens"] == 1800 and items[-1]["milliseconds"] == 11000


def test_a_model_call_item_holds_what_the_report_needs():
    out = {"meals": [{"name": "Idli", "est_cost_inr": 40.5}]}
    item = build_run_log("j", [call(output=out, attempts=3)], [], status="complete", started=0, finished=1)[0]
    assert (item["agent"], item["model_kind"], item["model_id"], item["system_sha"]) == ("meal_planner", "planner", "sonnet", "abc123def456")
    assert item["prompt"] == "Plan the week." and json.loads(item["output"]) == out
    assert (item["input_tokens"], item["output_tokens"], item["milliseconds"], item["attempts"], item["ok"]) == (900, 2300, 21000, 3, True)
    assert item["error"] == "" and "system_prompt" not in item           # only the fingerprint is kept


def test_a_failed_call_records_the_error_and_no_output():
    item = build_run_log("j", [call(output=None, error="RuntimeError: model down")], [], status="failed", started=0, finished=1)[0]
    assert item["ok"] is False and item["output"] == "" and item["error"] == "RuntimeError: model down"


def test_event_items():
    item = build_run_log("j", [], [Event("recipe", "dropped", 0, "the recipe for 'X': unsafe", at=5.0)],
                         status="partial", started=0, finished=9)[0]
    assert (item["stage"], item["event"], item["attempt"], item["detail"]) == ("recipe", "dropped", 0, "the recipe for 'X': unsafe")


def test_emails_and_secrets_never_reach_the_log():
    nasty = call(prompt="contact mom@example.com password=hunter2", output={"note": "write to a.b@c.org, key AKIAABCDEFGHIJKLMNOP"},
                 error="token=tok999 failed for x@y.io")
    events = [Event("s", "k", 0, "mail me@home.com, secret: s3cr3t", at=1.0)]
    text = json.dumps(build_run_log("j", [nasty], events, status="failed", started=0, finished=1,
                                    error="bad email q@r.com and api_key=zzz"))
    for leaked in ("mom@example.com", "hunter2", "a.b@c.org", "AKIAABCDEFGHIJKLMNOP", "tok999", "x@y.io", "me@home.com",
                   "s3cr3t", "q@r.com", "zzz"):
        assert leaked not in text, leaked


def test_long_text_is_cut_so_items_stay_small():
    items = build_run_log("j", [call(prompt="p" * 500_000, output={"x": "o" * 500_000})], [], status="complete", started=0, finished=1)
    assert all(len(json.dumps(i)) < 150_000 for i in items) and "cut," in items[0]["prompt"]


def test_items_have_no_floats_so_dynamodb_can_store_them():
    items = build_run_log("j", [call(output={"cost": 1.5, "meals": [{"est_cost_inr": 40.5}]})],
                          [Event("a", "b", 1, "c", at=2.5)], status="complete", started=0.5, finished=3.25,
                          usage={"totals": {"calls": 1, "input_tokens": 1, "output_tokens": 2}, "cost_usd": 0.001234},
                          stats={"seconds": 2.75, "stage_seconds": {"planning": 1.5}})
    assert not any(has_float(i) for i in items)


def test_items_expire_after_90_days():
    items = build_run_log("j", [call()], [], status="complete", started=0, finished=1000)
    assert RETENTION_DAYS == 90 and {i["expires_at"] for i in items} == {1000 + 90 * 86400}


def test_the_summary_stays_correct_without_usage_data():
    summary = build_run_log("j", [call(), call(started=101.0)], [], status="failed", started=0, finished=2, error="boom")[-1]
    assert (summary["calls"], summary["input_tokens"], summary["error"], summary["cost_usd_micro"]) == (2, 1800, "boom", 0)


def test_job_ids_are_unique():
    assert len({new_job_id() for _ in range(100)}) == 100


# ---------------------------------------------------------------- writers
def test_memory_writer_keeps_items():
    writer = MemoryRunLogWriter()
    writer.write([{"a": 1}])
    writer.write([{"b": 2}])
    assert writer.items == [{"a": 1}, {"b": 2}]


def test_file_writer_appends_json_lines(tmp_path):
    writer = FileRunLogWriter(tmp_path / "logs" / "run.jsonl")
    writer.write([{"seq": "0001", "text": "Rs 40 ünïcode"}])
    writer.write([{"seq": "0002"}])
    lines = (tmp_path / "logs" / "run.jsonl").read_text(encoding="utf-8").splitlines()
    assert [json.loads(l)["seq"] for l in lines] == ["0001", "0002"] and "ünïcode" in lines[0]


# ---------------------------------------------------------------- the client records its calls
def make_client(outcomes):
    from tests.fakes import Result
    from pydantic import BaseModel

    class Pong(BaseModel):
        word: str

    state = {"n": 0}

    class Agent:
        def __call__(self, prompt, structured_output_model=None):
            outcome = outcomes[min(state["n"], len(outcomes) - 1)]
            state["n"] += 1
            if isinstance(outcome, BaseException):
                raise outcome
            return Result(Pong(word="pong"), 11, 3)

    settings = BedrockSettings(region="us-east-1", planner_model_id="sonnet-id", fast_model_id="haiku-id")
    return BedrockClient(settings, model_factory=lambda k: k, agent_factory=lambda m, s: Agent(), sleep=lambda x: None,
                         jitter=lambda: 0), Pong


def test_a_successful_call_is_recorded():
    client, Pong = make_client([None])
    with client.record_calls() as calls:
        client.run("pinger", "fast", "Be brief.", "Say pong", Pong)
    (rec,) = calls
    assert (rec.agent, rec.kind, rec.model_id, rec.prompt, rec.output) == ("pinger", "fast", "haiku-id", "Say pong", {"word": "pong"})
    assert (rec.input_tokens, rec.output_tokens, rec.attempts, rec.error) == (11, 3, 1, None)
    assert len(rec.system_sha) == 12 and rec.milliseconds >= 0 and rec.started > 1_700_000_000


def test_the_system_fingerprint_changes_with_the_system_prompt():
    client, Pong = make_client([None])
    with client.record_calls() as calls:
        client.run("a", "fast", "Prompt one", "x", Pong)
        client.run("a", "fast", "Prompt one", "x", Pong)
        client.run("a", "fast", "Prompt two", "x", Pong)
    assert calls[0].system_sha == calls[1].system_sha != calls[2].system_sha


def test_a_failed_call_is_recorded_with_its_error():
    client, Pong = make_client([ValueError("bad request")])
    with client.record_calls() as calls:
        with pytest.raises(ValueError):
            client.run("pinger", "fast", "s", "p", Pong)
    assert calls[0].output is None and calls[0].error == "ValueError: bad request" and calls[0].input_tokens == 0


def test_throttling_retries_are_counted():
    from tests.test_bedrock_client_helpers import throttled
    client, Pong = make_client([throttled(), throttled(), None])
    with client.record_calls() as calls:
        client.run("pinger", "fast", "s", "p", Pong)
    assert calls[0].attempts == 3 and calls[0].error is None


def test_giving_up_after_throttling_is_recorded():
    from tests.test_bedrock_client_helpers import throttled
    from project_nutrition.services import BedrockThrottled
    client, Pong = make_client([throttled()])
    with client.record_calls() as calls:
        with pytest.raises(BedrockThrottled):
            client.run("pinger", "fast", "s", "p", Pong)
    assert calls[0].attempts == 5 and "BedrockThrottled" in calls[0].error


def test_an_email_in_a_prompt_stops_the_call_and_nothing_is_recorded():
    from project_nutrition.services import PrivacyError
    client, Pong = make_client([None])
    with client.record_calls() as calls:
        with pytest.raises(PrivacyError):
            client.run("pinger", "fast", "s", "mail x@y.com", Pong)
    assert calls == []


def test_recording_stops_when_the_block_ends():
    client, Pong = make_client([None])
    with client.record_calls() as calls:
        client.run("a", "fast", "s", "p", Pong)
    client.run("a", "fast", "s", "p", Pong)
    assert len(calls) == 1 and client._listeners == []


def test_calls_from_many_threads_are_all_recorded():
    client, Pong = make_client([None])
    with client.record_calls() as calls:
        with ThreadPoolExecutor(8) as pool:
            list(pool.map(lambda i: client.run(f"a{i}", "fast", "s", "p", Pong), range(40)))
    assert len(calls) == 40 and {c.agent for c in calls} == {f"a{i}" for i in range(40)}


# ---------------------------------------------------------------- the pipeline writes the log
def test_a_pipeline_run_writes_one_item_per_model_call(spike):
    writer = MemoryRunLogWriter()
    client = PipelineFake().client()
    result = run_pipeline(client, spike, run_log=writer, job_id="job-42")
    calls = [i for i in writer.items if i["kind"] == "model_call"]
    assert len(calls) == result.usage["totals"]["calls"] == 6                      # acceptance: an entry per agent step
    assert {c["agent"] for c in calls} == {"meal_planner", "ingredient", "recipe"} and all(c["ok"] for c in calls)
    assert {i["job_id"] for i in writer.items} == {"job-42"} and result.job_id == "job-42"
    assert [i["seq"] for i in writer.items] == [f"{n:04d}" for n in range(1, len(writer.items) + 1)]
    summary = writer.items[-1]
    assert summary["kind"] == "summary" and summary["status"] == "complete" and summary["calls"] == 6
    assert summary["input_tokens"] == result.usage["totals"]["input_tokens"] and summary["cost_usd_micro"] > 0
    assert json.loads(summary["stats"])["meals_final"] == 28


def test_the_log_shows_what_the_safety_check_did(spike):
    def planner(prompt):
        out = default_planner(prompt)
        out["meals"][5].update(name="Peanut Rice", key_ingredients=["rice", "peanuts"])
        return out

    fake = PipelineFake(planner=planner, plan_fix=lambda p: {"meals": [
        {"day": 2, "slot": "lunch", "name": "Dish A", "key_ingredients": ["rice"], "est_cost_inr": 90}]})
    writer = MemoryRunLogWriter()
    run_pipeline(fake.client(), spike, run_log=writer)
    events = [(i["stage"], i["event"]) for i in writer.items if i["kind"] == "event"]
    for expected in [("meal_planner", "checked"), ("meal_planner", "fix_requested"), ("meal_planner", "fixed"),
                     ("ingredient", "checked"), ("recipe", "checked"), ("shopping_list", "built")]:
        assert expected in events, expected
    fix_event = next(i for i in writer.items if i.get("event") == "fix_requested")
    assert "Mother is allergic to nuts" in fix_event["detail"]
    assert {c["agent"] for c in writer.items if c["kind"] == "model_call"} == {
        "meal_planner", "meal_planner_fix", "ingredient", "recipe"}


def test_a_failed_run_is_logged_too(spike):
    writer = MemoryRunLogWriter()
    with pytest.raises(PipelineFailed):
        run_pipeline(PipelineFake(planner=raises("model down")).client(), spike, run_log=writer)
    calls = [i for i in writer.items if i["kind"] == "model_call"]
    assert len(calls) == 3 and all(not c["ok"] and "model down" in c["error"] for c in calls)
    assert writer.items[-1]["status"] == "failed" and "could not plan" in writer.items[-1]["error"]


def test_a_partial_run_is_logged_as_partial(spike):
    def recipe(prompt):
        if "- Dish A:" in prompt:
            raise RuntimeError("down")
        return default_recipe(prompt)

    writer = MemoryRunLogWriter()
    run_pipeline(PipelineFake(recipe=recipe).client(), spike, run_log=writer)
    assert writer.items[-1]["status"] == "partial"
    assert any(i.get("event") == "group_failed" for i in writer.items)


def test_an_email_in_a_model_reply_is_rejected_retried_and_never_logged(spike):
    calls = []

    def planner(prompt):
        calls.append(prompt)
        out = default_planner(prompt)
        if len(calls) == 1:
            out["meals"][0]["name"] = "Dish A (write to cook@home.com)"
        return out

    writer = MemoryRunLogWriter()
    result = run_pipeline(PipelineFake(planner=planner).client(), spike, run_log=writer)
    assert result.complete and len(calls) == 2                       # the bad reply was rejected, the retry worked
    assert "cook@home.com" not in json.dumps(writer.items)
    first = next(i for i in writer.items if i["kind"] == "model_call")
    assert first["ok"] is False and "email address" in first["error"] and first["output"] == ""
    assert "email address" in calls[1] and "cook@home.com" not in calls[1]   # the feedback does not repeat the address


def test_a_model_that_keeps_sending_emails_fails_the_stage_without_leaking(spike):
    def planner(prompt):
        out = default_planner(prompt)
        out["meals"][0]["name"] = "Dish A (cook@home.com)"
        return out

    writer = MemoryRunLogWriter()
    with pytest.raises(PipelineFailed):
        run_pipeline(PipelineFake(planner=planner).client(), spike, run_log=writer)
    assert "cook@home.com" not in json.dumps(writer.items) and writer.items[-1]["status"] == "failed"


def test_log_items_have_no_floats(spike):
    writer = MemoryRunLogWriter()
    run_pipeline(PipelineFake().client(), spike, run_log=writer)
    assert not any(has_float(i) for i in writer.items)


def test_a_writer_that_fails_does_not_lose_the_plan(spike):
    class Broken:
        def write(self, items):
            raise OSError("disk full")

    result = run_pipeline(PipelineFake().client(), spike, run_log=Broken())
    assert result.complete and any(e.kind == "run_log_failed" for e in result.events)


def test_without_a_writer_nothing_is_stored_and_a_job_id_is_still_made(spike):
    result = run_pipeline(PipelineFake().client(), spike)
    assert len(result.job_id) == 32


def test_the_file_writer_works_with_the_pipeline(spike, tmp_path):
    run_pipeline(PipelineFake().client(), spike, run_log=FileRunLogWriter(tmp_path / "run.jsonl"), job_id="j9")
    rows = [json.loads(line) for line in (tmp_path / "run.jsonl").read_text().splitlines()]
    assert rows[0]["job_id"] == "j9" and rows[-1]["kind"] == "summary"


def test_two_runs_with_one_client_log_their_own_calls_only(spike):
    client = PipelineFake().client()
    first, second = MemoryRunLogWriter(), MemoryRunLogWriter()
    run_pipeline(client, spike, run_log=first)
    run_pipeline(client, spike, run_log=second)
    assert [i["kind"] for i in first.items].count("model_call") == [i["kind"] for i in second.items].count("model_call") == 6
    assert second.items[-1]["calls"] == 6
