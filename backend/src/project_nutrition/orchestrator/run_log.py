"""The run log (NFR-REL-03, NFR-CST-02, ADR-0008 RunLog table).

One run of the pipeline becomes a list of small items, in time order:
    model_call  every call to a model: agent, prompt, answer, tokens, time, tries, error
    event       every step of the safety workflow: checked, fix requested, fixed, dropped, failed attempts
    summary     last item: status, stage timings, token totals and the estimated cost

Rules:
- No email addresses and no secrets. Text is scrubbed before it goes into an item (see services/privacy.py).
- Long text is cut at 60,000 characters, so every item stays far below DynamoDB's 400 KB limit.
- Items hold only text, whole numbers and true/false. DynamoDB cannot store Python floats, and the answer from a
  model has floats, so it is stored as JSON text.
- Items expire after 90 days (expires_at, a DynamoDB time-to-live field).
- The system prompt is not stored, only its short fingerprint (system_sha), because it is long and does not change.

The writer is an interface. A memory writer (tests) and a file writer (local use) are here. The DynamoDB writer is
built with the database layer (Task 17).
"""
import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Protocol

from project_nutrition.orchestrator.safety_workflow import Event
from project_nutrition.services.call_log import CallRecord
from project_nutrition.services.privacy import scrub

RETENTION_DAYS = 90


class RunLogWriter(Protocol):
    def write(self, items: list) -> None: ...


@dataclass
class MemoryRunLogWriter:
    """Keeps the items in a list. For tests."""

    items: list = field(default_factory=list)

    def write(self, items: list) -> None:
        self.items.extend(items)


class FileRunLogWriter:
    """Appends the items to a file, one JSON object per line. For local debugging and for the report."""

    def __init__(self, path):
        self.path = Path(path)

    def write(self, items: list) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            for item in items:
                handle.write(json.dumps(item, ensure_ascii=False) + "\n")


def new_job_id() -> str:
    return uuid.uuid4().hex


def _iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, tz=timezone.utc).isoformat(timespec="milliseconds")


def build_run_log(job_id: str, calls: list, events: list, *, status: str, started: float, finished: float,
                  error: Optional[str] = None, stats: Optional[dict] = None, usage: Optional[dict] = None,
                  retention_days: int = RETENTION_DAYS) -> list:
    """Items for one run, in time order, numbered 0001, 0002 and so on. The summary is last."""
    expires = int(finished + retention_days * 86400)
    timeline = []
    for c in calls:
        timeline.append((c.started, 0, {
            "kind": "model_call", "agent": c.agent, "model_kind": c.kind, "model_id": c.model_id,
            "system_sha": c.system_sha, "prompt": scrub(c.prompt),
            "output": scrub(json.dumps(c.output, ensure_ascii=False)) if c.output is not None else "",
            "error": scrub(c.error) if c.error else "", "ok": c.error is None,
            "input_tokens": int(c.input_tokens), "output_tokens": int(c.output_tokens),
            "milliseconds": int(c.milliseconds), "attempts": int(c.attempts)}, c.started))
    for e in events:
        timeline.append((e.at, 1, {
            "kind": "event", "stage": e.stage, "event": e.kind, "attempt": int(e.attempt), "detail": scrub(e.detail)}, e.at))
    timeline.sort(key=lambda row: (row[0], row[1]))

    items = []
    for number, (_, _, body, at) in enumerate(timeline, 1):
        items.append({"job_id": job_id, "seq": f"{number:04d}", "at": _iso(at), "expires_at": expires, **body})

    totals = (usage or {}).get("totals", {})
    items.append({
        "job_id": job_id, "seq": f"{len(items) + 1:04d}", "at": _iso(finished), "expires_at": expires, "kind": "summary",
        "status": status, "error": scrub(error) if error else "", "milliseconds": round((finished - started) * 1000),
        "calls": int(totals.get("calls", len(calls))),
        "input_tokens": int(totals.get("input_tokens", sum(c.input_tokens for c in calls))),
        "output_tokens": int(totals.get("output_tokens", sum(c.output_tokens for c in calls))),
        "cost_usd_micro": round(float((usage or {}).get("cost_usd", 0.0)) * 1_000_000),
        "stats": scrub(json.dumps(stats or {}, default=str, ensure_ascii=False))})
    return items


def save_run_log(writer: Optional[RunLogWriter], job_id: str, calls: list, events: list, *, status: str, started: float,
                 usage: Optional[dict] = None, error: Optional[str] = None, stats: Optional[dict] = None) -> None:
    """Build the log and give it to the writer. Never raises: losing a log must not lose the plan."""
    if writer is None:
        return
    try:
        writer.write(build_run_log(job_id, calls, events, status=status, started=started, finished=_now(),
                                   error=error, stats=stats, usage=usage))
    except Exception as exc:
        events.append(Event("pipeline", "run_log_failed", 0, f"{type(exc).__name__}: {exc}"))


def _now() -> float:
    import time
    return time.time()
