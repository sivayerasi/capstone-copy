"""Token counting and cost estimate (feeds the run log, Task 14, and the cost measurement, Task 16)."""
from collections import defaultdict
from dataclasses import dataclass
from threading import Lock

# USD per million tokens: (input, output). The Haiku figure comes from a 2026 pricing article.
# The Sonnet figure is from memory and is NOT confirmed. Check the Bedrock pricing page (ADR-0011).
PRICES_USD_PER_MILLION = {"planner": (3.0, 15.0), "fast": (1.0, 5.0)}


@dataclass(frozen=True)
class UsageRecord:
    agent: str
    kind: str
    model_id: str
    input_tokens: int
    output_tokens: int


class UsageTracker:
    """Collects the tokens used by every model call. Safe to share between threads."""

    def __init__(self):
        self._records: list[UsageRecord] = []
        self._lock = Lock()

    def record(self, agent: str, kind: str, model_id: str, input_tokens: int, output_tokens: int) -> UsageRecord:
        entry = UsageRecord(agent, kind, model_id, int(input_tokens), int(output_tokens))
        with self._lock:
            self._records.append(entry)
        return entry

    @classmethod
    def from_records(cls, records) -> "UsageTracker":
        tracker = cls()
        for r in records:
            tracker.record(r.agent, r.kind, r.model_id, r.input_tokens, r.output_tokens)
        return tracker

    def summary(self) -> dict:
        """Totals, per-agent totals and the estimated cost, as plain data for the run log."""
        return {"totals": self.totals(), "by_agent": self.by_agent(), "cost_usd": self.cost_usd()}

    @property
    def records(self) -> list[UsageRecord]:
        with self._lock:
            return list(self._records)

    def totals(self) -> dict:
        records = self.records
        return {"calls": len(records),
                "input_tokens": sum(r.input_tokens for r in records),
                "output_tokens": sum(r.output_tokens for r in records)}

    def by_agent(self) -> dict:
        out = defaultdict(lambda: {"calls": 0, "input_tokens": 0, "output_tokens": 0})
        for r in self.records:
            entry = out[r.agent]
            entry["calls"] += 1
            entry["input_tokens"] += r.input_tokens
            entry["output_tokens"] += r.output_tokens
        return dict(out)

    def cost_usd(self, prices=None) -> float:
        prices = PRICES_USD_PER_MILLION if prices is None else prices
        total = 0.0
        for r in self.records:
            price_in, price_out = prices[r.kind]
            total += r.input_tokens / 1_000_000 * price_in + r.output_tokens / 1_000_000 * price_out
        return round(total, 6)
