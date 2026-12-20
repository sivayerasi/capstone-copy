"""One record per model call, for the run log (NFR-REL-03). The Bedrock client makes them."""
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class CallRecord:
    agent: str              # for example "meal_planner" or "recipe_fix"
    kind: str               # "planner" (Sonnet) or "fast" (Haiku)
    model_id: str
    system_sha: str         # first 12 characters of the system prompt's SHA-256, so a prompt change can be traced
    prompt: str             # the request sent to the model
    output: Optional[dict]  # the answer, or None if the call failed
    error: Optional[str]    # why it failed, or None
    input_tokens: int
    output_tokens: int
    started: float          # seconds since 1970 (time.time)
    milliseconds: int       # how long the call took, including waits for retries
    attempts: int           # tries used because of "too many requests" (1 means no retry was needed)
